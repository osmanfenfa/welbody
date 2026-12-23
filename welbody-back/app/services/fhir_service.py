"""
HL7 FHIR R4 export, so a patient's record can be sent to another hospital or a national
system (e.g. a DHIS2 / OpenHIM / HAPI FHIR server).

Mapping
- Patient            <- patients (identifier: the Welbody patient ID)
- Encounter          <- triage visits and consultations
- Observation        <- triage vital signs (LOINC) and lab results
- Condition          <- consultation diagnoses
- ServiceRequest     <- lab requests
- MedicationRequest  <- prescriptions
Codes are LOINC for vitals, FHIR terminology for status and interpretation; free text is
kept as text. Resource ids are the Welbody ids, so a re-export updates rather than duplicates.
"""
import json
import re
from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.consultation import Consultation
from app.models.hospital import Hospital
from app.models.lab import LabRequest, LabResult
from app.models.patient import Patient
from app.models.prescription import Prescription
from app.models.triage import Triage

ID_SYSTEM = "urn:welbody:patient-id"
LOINC = "http://loinc.org"
OBS_CATEGORY = "http://terminology.hl7.org/CodeSystem/observation-category"
INTERPRETATION = "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation"
ACT_CODE = "http://terminology.hl7.org/CodeSystem/v3-ActCode"
UCUM = "http://unitsofmeasure.org"


def _ref(kind: str, rid: str) -> dict:
    return {"reference": f"{kind}/{rid}"}


def _instant(value: Optional[datetime]) -> Optional[str]:
    return value.replace(microsecond=0).isoformat() + "Z" if value else None


def _clean_id(value: Any) -> str:
    """FHIR ids: letters, digits, '-' and '.', at most 64 characters."""
    return re.sub(r"[^A-Za-z0-9\-.]", "-", str(value))[:64]


def _prune(obj):
    """Drop empty values: FHIR forbids nulls and empty strings, lists and objects."""
    if isinstance(obj, dict):
        out = {k: _prune(v) for k, v in obj.items()}
        return {k: v for k, v in out.items() if v not in (None, "", [], {})}
    if isinstance(obj, list):
        return [x for x in (_prune(v) for v in obj) if x not in (None, "", [], {})]
    return obj


def _gender(value: Optional[str]) -> str:
    v = (value or "").strip().lower()
    return {"m": "male", "male": "male", "f": "female", "female": "female", "o": "other", "other": "other"}.get(v, "unknown")


def _birth_date(value: Optional[str]) -> Optional[str]:
    try:
        return date.fromisoformat((value or "")[:10]).isoformat()
    except ValueError:
        return None


def patient_resource(p: Patient, hospital: Optional[Hospital]) -> dict:
    return _prune({
        "resourceType": "Patient",
        "id": _clean_id(p.patient_id),
        "meta": {"lastUpdated": _instant(p.updated_at)},
        "identifier": [{"use": "usual", "system": ID_SYSTEM, "value": p.patient_id}],
        "name": [{"use": "official", "family": p.last_name, "given": [p.first_name] if p.first_name else []}],
        "gender": _gender(p.gender),
        "birthDate": _birth_date(p.date_of_birth),
        "telecom": [{"system": "phone", "value": p.phone, "use": "mobile"}] if p.phone else [],
        "address": [{"text": p.address}] if p.address else [],
        "managingOrganization": {"display": hospital.name} if hospital else None,
    })


# Triage vital signs as typed by staff ("120/80 mmHg", "72 bpm", "37.2", "98%").
_VITALS = {
    "heart_rate": ("8867-4", "Heart rate", "/min", "/min"),
    "temperature": ("8310-5", "Body temperature", "Cel", "°C"),
    "oxygen_saturation": ("59408-5", "Oxygen saturation in Arterial blood by Pulse oximetry", "%", "%"),
    "respiratory_rate": ("9279-1", "Respiratory rate", "/min", "/min"),
    "weight": ("29463-7", "Body weight", "kg", "kg"),
}
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def _vital_observations(t: Triage, subject: dict, encounter: dict) -> list[dict]:
    try:
        vitals = json.loads(t.vital_signs) if t.vital_signs else {}
    except ValueError:
        vitals = {}
    if not isinstance(vitals, dict):
        return []
    base = {
        "resourceType": "Observation", "status": "final", "subject": subject, "encounter": encounter,
        "effectiveDateTime": _instant(t.created_at),
        "category": [{"coding": [{"system": OBS_CATEGORY, "code": "vital-signs", "display": "Vital Signs"}]}],
    }
    out = []
    bp = str(vitals.get("blood_pressure") or "")
    nums = _NUMBER.findall(bp)
    if len(nums) >= 2:
        out.append({**base, "id": _clean_id(f"{t.triage_id}-bp"),
                    "code": {"coding": [{"system": LOINC, "code": "85354-9", "display": "Blood pressure panel"}], "text": "Blood pressure"},
                    "component": [
                        {"code": {"coding": [{"system": LOINC, "code": "8480-6", "display": "Systolic blood pressure"}]},
                         "valueQuantity": {"value": float(nums[0]), "unit": "mmHg", "system": UCUM, "code": "mm[Hg]"}},
                        {"code": {"coding": [{"system": LOINC, "code": "8462-4", "display": "Diastolic blood pressure"}]},
                         "valueQuantity": {"value": float(nums[1]), "unit": "mmHg", "system": UCUM, "code": "mm[Hg]"}},
                    ]})
    for key, (code, display, ucum, unit) in _VITALS.items():
        raw = str(vitals.get(key) or "").strip()
        if not raw:
            continue
        m = _NUMBER.search(raw)
        value = ({"valueQuantity": {"value": float(m.group()), "unit": unit, "system": UCUM, "code": ucum}}
                 if m else {"valueString": raw})
        out.append({**base, "id": _clean_id(f"{t.triage_id}-{key}"),
                    "code": {"coding": [{"system": LOINC, "code": code, "display": display}], "text": display}, **value})
    return out


def _flag(abnormal: Optional[str]) -> Optional[dict]:
    code = {"normal": ("N", "Normal"), "abnormal": ("A", "Abnormal"), "critical": ("AA", "Critical abnormal")}.get(
        (abnormal or "").strip().lower())
    return {"coding": [{"system": INTERPRETATION, "code": code[0], "display": code[1]}]} if code else None


def everything(db: Session, patient: Patient) -> dict:
    """Patient/$everything: the whole record as a FHIR collection Bundle."""
    pid, hid = patient.patient_id, patient.hospital_id
    hospital = db.query(Hospital).filter(Hospital.hospital_id == hid).first()
    subject = _ref("Patient", _clean_id(pid))
    resources = [patient_resource(patient, hospital)]

    def rows(model, order):
        return db.query(model).filter(model.patient_id == pid, model.hospital_id == hid).order_by(order).all()

    for t in rows(Triage, Triage.created_at):
        enc_id = _clean_id(f"triage-{t.triage_id}")
        reason = None
        try:
            notes = json.loads(t.assessment_notes) if t.assessment_notes else {}
            reason = notes.get("complaints") if isinstance(notes, dict) else None
        except ValueError:
            reason = t.assessment_notes
        resources.append({
            "resourceType": "Encounter", "id": enc_id, "status": "finished",
            "class": {"system": ACT_CODE, "code": "EMER" if (t.priority or "") == "emergency" else "AMB"},
            "type": [{"text": "Triage"}], "subject": subject, "period": {"start": _instant(t.created_at)},
            "priority": {"text": t.priority} if t.priority else None,
            "reasonCode": [{"text": reason}] if reason else None,
        })
        resources += _vital_observations(t, subject, _ref("Encounter", enc_id))

    for c in rows(Consultation, Consultation.consultation_date):
        enc_id = _clean_id(f"consultation-{c.id}")
        resources.append({
            "resourceType": "Encounter", "id": enc_id, "status": "finished",
            "class": {"system": ACT_CODE, "code": "AMB"}, "type": [{"text": "Consultation"}],
            "subject": subject, "period": {"start": _instant(c.consultation_date)},
            "participant": [{"individual": {"display": c.doctor_name}}],
            "reasonCode": [{"text": c.chief_complaint}] if c.chief_complaint else None,
        })
        if c.diagnosis:
            resources.append({
                "resourceType": "Condition", "id": _clean_id(f"diagnosis-{c.id}"),
                "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical", "code": "active"}]},
                "verificationStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-ver-status", "code": "confirmed"}]},
                "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-category", "code": "encounter-diagnosis"}]}],
                "code": {"text": c.diagnosis}, "subject": subject, "encounter": _ref("Encounter", enc_id),
                "recordedDate": _instant(c.consultation_date), "recorder": {"display": c.doctor_name},
                "note": [{"text": c.assessment}] if c.assessment else None,
            })

    status_map = {"requested": "active", "pending": "active", "in_progress": "active", "completed": "completed", "cancelled": "revoked"}
    for r in rows(LabRequest, LabRequest.requested_date):
        st = r.status.value if hasattr(r.status, "value") else str(r.status)
        pr = r.priority.value if hasattr(r.priority, "value") else str(r.priority or "routine")
        resources.append({
            "resourceType": "ServiceRequest", "id": _clean_id(r.request_id), "status": status_map.get(st, "unknown"),
            "intent": "order", "priority": {"emergency": "stat", "urgent": "urgent"}.get(pr, "routine"),
            "category": [{"coding": [{"system": "http://snomed.info/sct", "code": "108252007", "display": "Laboratory procedure"}]}],
            "code": {"text": r.test_type, "coding": [{"code": r.test_code}] if r.test_code else None},
            "subject": subject, "authoredOn": _instant(r.requested_date), "requester": {"display": r.doctor_name},
            "reasonCode": [{"text": r.clinical_indication}] if r.clinical_indication else None,
        })

    for res in rows(LabResult, LabResult.result_date):
        value = ({"valueQuantity": _prune({"value": res.result_numeric, "unit": res.result_unit})}
                 if res.result_numeric is not None else {"valueString": res.result_data})
        resources.append({
            "resourceType": "Observation", "id": _clean_id(res.result_id), "status": "final",
            "category": [{"coding": [{"system": OBS_CATEGORY, "code": "laboratory", "display": "Laboratory"}]}],
            "code": {"text": res.test_type}, "subject": subject, "basedOn": [_ref("ServiceRequest", _clean_id(res.request_id))],
            "effectiveDateTime": _instant(res.completed_date or res.result_date), **value,
            "interpretation": [_flag(res.abnormal_flag)] if _flag(res.abnormal_flag) else None,
            "referenceRange": [{"text": res.reference_range}] if res.reference_range else None,
            "note": [{"text": t} for t in (res.result_data if res.result_numeric is not None else None, res.interpretation) if t],
            "performer": [{"display": res.technician_name}] if res.technician_name else None,
        })

    rx_status = {"draft": "draft", "issued": "active", "dispensed": "active", "completed": "completed", "cancelled": "cancelled"}
    for rx in rows(Prescription, Prescription.prescribed_date):
        st = rx.status.value if hasattr(rx.status, "value") else str(rx.status)
        freq = rx.frequency.value if hasattr(rx.frequency, "value") else rx.frequency
        route = rx.route.value if hasattr(rx.route, "value") else rx.route
        dosage_text = " ".join(filter(None, [rx.dose, (freq or "").replace("_", " "), rx.custom_frequency,
                                             f"for {rx.duration}" if rx.duration else None]))
        resources.append({
            "resourceType": "MedicationRequest", "id": _clean_id(rx.prescription_id), "status": rx_status.get(st, "unknown"),
            "intent": "order", "subject": subject, "authoredOn": _instant(rx.prescribed_date),
            "requester": {"display": rx.doctor_name},
            "medicationCodeableConcept": {"text": rx.medication_name,
                                          "coding": [{"code": rx.medication_code}] if rx.medication_code else None},
            "reasonCode": [{"text": rx.clinical_indication}] if rx.clinical_indication else None,
            "dosageInstruction": [{"text": dosage_text, "route": {"text": route} if route else None,
                                   "patientInstruction": rx.instructions}],
            "dispenseRequest": {"quantity": {"value": float(rx.total_quantity)}} if _is_number(rx.total_quantity) else None,
        })

    return bundle("collection", [_prune(r) for r in resources])


def _is_number(v) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def bundle(kind: str, resources: list[dict], total: Optional[int] = None) -> dict:
    out = {
        "resourceType": "Bundle", "type": kind,
        "timestamp": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        "entry": [{"fullUrl": f"urn:welbody:{r['resourceType']}/{r['id']}", "resource": r} for r in resources],
    }
    if total is not None:
        out["total"] = total
    return out


def capability_statement() -> dict:
    return {
        "resourceType": "CapabilityStatement", "status": "active", "kind": "instance", "fhirVersion": "4.0.1",
        "format": ["application/fhir+json"], "date": date.today().isoformat(),
        "software": {"name": "Welbody"},
        "rest": [{
            "mode": "server",
            "security": {"description": "Bearer token from /auth/login; permission fhir.export"},
            "resource": [{
                "type": "Patient", "interaction": [{"code": "read"}, {"code": "search-type"}],
                "searchParam": [{"name": "identifier", "type": "token"}, {"name": "name", "type": "string"}],
                "operation": [{"name": "everything", "definition": "http://hl7.org/fhir/OperationDefinition/Patient-everything"}],
            }],
        }],
    }
