import json
from datetime import datetime, timedelta
from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.db.tenant import system_access
from app.models.assignment import Assignment
from app.models.hospital import Hospital
from app.models.lab_test_type import LabTestType
from app.models.consultation import Consultation, ConsultationStatus
from app.models.lab import LabRequest, LabResult, TestStatus
from app.models.patient import Patient
from app.models.prescription import Prescription, PrescriptionStatus
from app.models.triage import Triage
from app.models.user import User
from app.schemas.consultation import ConsultationCreateRequest, ConsultationResponse
from app.schemas.lab import LabRequestBatchCreateRequest, LabRequestCreateRequest, LabRequestResponse, LabResultResponse
from app.schemas.prescription import PrescriptionCheckRequest, PrescriptionCreateRequest, PrescriptionResponse
from app.core.clinical_forms import triage_colour
from app.services import access_service, assignment_service, drug_safety, monitor_service, record_service
from app.services.audit_service import AuditService
from app.models.operations import FreeCareEnrolment
from app.services.export_service import ROLE_LABELS
from app.utils.report_pdf import build_patient_report

router = APIRouter(prefix="/doctor", tags=["doctor"])

class AssignmentCreateRequest(BaseModel):
    staff_id: str
    staff_role: Optional[Literal["nurse", "surgeon"]] = None
    staff_name: Optional[str] = None  # ignored: the name is taken from the staff account
    specialty: Optional[str] = None
    task_description: Optional[str] = None
    care_instructions: Optional[str] = None
    special_notes: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None

class AssignmentResponse(BaseModel):
    assignment_id: str
    patient_id: str
    patient_name: Optional[str] = None
    staff_name: str
    staff_id: Optional[str] = None
    staff_role: str
    specialty: Optional[str] = None
    assigning_doctor: str
    status: str
    task_description: Optional[str] = None
    care_instructions: Optional[str] = None
    special_notes: Optional[str] = None
    assigned_date: datetime
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None

    class Config:
        from_attributes = True

def _generate_id(db: Session, field, prefix: str) -> str:
    day_prefix = datetime.utcnow().strftime("%Y%m%d")
    # IDs are unique across all hospitals, so the next number must be read globally (RLS would hide other hospitals' IDs).
    with system_access(db):
        latest = (
            db.query(field)
            .filter(field.like(f"{prefix}-{day_prefix}-%"))
            .order_by(field.desc())
            .first()
        )
    next_number = 1
    if latest and latest[0]:
        try:
            next_number = int(str(latest[0]).split("-")[-1]) + 1
        except Exception:
            next_number = 1
    return f"{prefix}-{day_prefix}-{str(next_number).zfill(4)}"

def _doctor_profile(db: Session, current_user: dict) -> tuple[str, Optional[str], Optional[str]]:
    db_user = db.query(User).filter(User.user_id == current_user.get("user_id")).first()
    if not db_user:
        return current_user.get("user_id") or "Unknown Doctor", None, None
    return db_user.full_name or db_user.username, None, db_user.user_id

def _parse_triage(record: Optional[Triage]) -> Optional[dict]:
    if not record:
        return None
    complaints = None
    notes = None
    if record.assessment_notes:
        try:
            parsed = json.loads(record.assessment_notes)
            if isinstance(parsed, dict):
                complaints = parsed.get("complaints")
                notes = parsed.get("triage_notes")
        except Exception:
            notes = record.assessment_notes
    vital_signs = None
    if record.vital_signs:
        try:
            vital_signs = json.loads(record.vital_signs)
        except Exception:
            vital_signs = {"value": record.vital_signs}
    return {
        "triage_id": record.triage_id,
        "encounter_number": record.encounter_number,
        "status": record.status,
        "category": record.category,
        "colour": triage_colour(record.category),
        "acuity": record.acuity,
        "tews": record.tews_score,
        "officer_name": record.nurse_name,
        "priority": record.priority,
        "complaints": complaints,
        "vital_signs": vital_signs,
        "triage_notes": notes,
        "created_at": record.created_at,
    }

def _latest_triage(db: Session, patient_id: str) -> Optional[Triage]:
    return (
        db.query(Triage)
        .filter(Triage.patient_id == patient_id)
        .order_by(Triage.created_at.desc(), Triage.id.desc())
        .first()
    )

def _get_patient_or_404(db: Session, patient_id: str, hospital_id: str) -> Patient:
    patient = db.query(Patient).filter(Patient.patient_id == patient_id, Patient.hospital_id == hospital_id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    return patient


def _open_patient(db: Session, patient_id: str, hospital_id: str, current_user: dict) -> Patient:
    """The patient, if this doctor may open the record (app/services/access_service.py)."""
    patient = _get_patient_or_404(db, patient_id, hospital_id)
    access_service.require_access(db, current_user, patient)
    return patient


class EmergencyAccessRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=500)

    @field_validator("reason", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v

@router.get("/patients")
def list_registered_patients(
    q: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("patient.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    query = db.query(Patient).filter(Patient.hospital_id == hospital_id)
    limit = max(1, min(limit, 200))
    restricted = access_service.restricted(current_user)
    # Without a search a doctor sees their own patients and the waiting queue. A search
    # also finds other patients, listed by name only, so emergency access can be requested.
    if restricted and not q:
        query = query.filter(access_service.accessible_condition(current_user["user_id"]))
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Patient.patient_id.ilike(pattern),
                Patient.first_name.ilike(pattern),
                Patient.last_name.ilike(pattern),
                Patient.phone.ilike(pattern),
            )
        )
    total = query.count()
    patients = query.order_by(Patient.updated_at.desc()).offset(skip).limit(limit).all()
    open_ids = set()
    if restricted and patients:
        open_ids = {pid for (pid,) in db.query(Patient.patient_id).filter(
            Patient.patient_id.in_([p.patient_id for p in patients]),
            access_service.accessible_condition(current_user["user_id"]),
        )}
    rows = []
    for patient in patients:
        if restricted and patient.patient_id not in open_ids:
            rows.append({
                "patient_id": patient.patient_id, "first_name": patient.first_name, "last_name": patient.last_name,
                "gender": patient.gender, "access": "restricted", "updated_at": patient.updated_at,
            })
            continue
        rows.append(
            {
                "patient_id": patient.patient_id,
                "first_name": patient.first_name,
                "middle_name": patient.middle_name,
                "last_name": patient.last_name,
                "date_of_birth": patient.date_of_birth,
                "age": patient.age,
                "age_unit": patient.age_unit,
                "gender": record_service.display_sex(patient.gender),
                "hospital_number": patient.hospital_number,
                "identification_status": patient.identification_status,
                "phone": patient.phone,
                "address": patient.address,
                "notes": patient.notes,
                "latest_triage": _parse_triage(_latest_triage(db, patient.patient_id)),
                "access": "open",
                "updated_at": patient.updated_at,
            }
        )
    return {"total": total, "patients": rows}


@router.post("/patients/{patient_id}/emergency-access", status_code=status.HTTP_201_CREATED)
def request_emergency_access(
    patient_id: str,
    payload: EmergencyAccessRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("patient.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    """Break-glass: open a record outside your care team for BREAK_GLASS_HOURS, stating why.
    Audited, and the admin is alerted and reviews it."""
    patient = _get_patient_or_404(db, patient_id, hospital_id)
    grant = access_service.grant_emergency_access(db, current_user, patient, payload.reason)
    AuditService.log_for_user(db, current_user, "BREAK_GLASS", f"/doctor/patients/{patient_id}/emergency-access",
                              "POST", f"Emergency access until {grant.expires_at:%Y-%m-%d %H:%M} UTC. Reason: {payload.reason}",
                              patient_id=patient_id)
    monitor_service.break_glass(hospital_id, current_user["username"], patient_id, payload.reason)
    return {"patient_id": patient_id, "expires_at": grant.expires_at, "hours": settings.BREAK_GLASS_HOURS}

@router.get("/patients/{patient_id}")
def get_patient_record(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("patient.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    patient = _get_patient_or_404(db, patient_id, hospital_id)
    access = access_service.require_access(db, current_user, patient)
    grant = access_service.active_grant(db, current_user["user_id"], patient_id) if access == "emergency" else None
    return {
        "access": access,
        "emergency_access_until": grant.expires_at if grant else None,
        "patient_id": patient.patient_id,
        "first_name": patient.first_name,
        "middle_name": patient.middle_name,
        "last_name": patient.last_name,
        "date_of_birth": patient.date_of_birth,
        "age": patient.age,
        "age_unit": patient.age_unit,
        "gender": record_service.display_sex(patient.gender),
        "hospital_number": patient.hospital_number,
        "identification_status": patient.identification_status,
        "phone": patient.phone,
        "address": patient.address,
        "allergies": patient.allergies,
        "notes": patient.notes,
        "created_at": patient.created_at,
        "latest_triage": _parse_triage(_latest_triage(db, patient.patient_id)),
    }

@router.post("/patients/{patient_id}/consultations", response_model=ConsultationResponse, status_code=status.HTTP_201_CREATED)
def create_consultation(
    patient_id: str,
    payload: ConsultationCreateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("consultation.create")),
    hospital_id: str = Depends(get_hospital_id),
):
    patient = _open_patient(db, patient_id, hospital_id, current_user)
    doctor_name, doctor_specialty, doctor_id = _doctor_profile(db, current_user)
    if patient.primary_doctor_id is None and doctor_id:
        patient.primary_doctor_id = doctor_id  # taken from the waiting queue
    consultation = Consultation(
        patient_id=patient_id,
        hospital_id=hospital_id,
        doctor_name=doctor_name,
        doctor_id=doctor_id,
        doctor_specialty=payload.doctor_specialty or doctor_specialty,
        consultation_type=payload.consultation_type,
        status=ConsultationStatus.COMPLETED,
        chief_complaint=payload.chief_complaint,
        history_of_present_illness=payload.history_of_present_illness,
        physical_examination=payload.physical_examination,
        assessment=payload.assessment,
        diagnosis=payload.diagnosis,
        differential_diagnosis=payload.differential_diagnosis,
        treatment_plan=payload.treatment_plan,
        care_notes=payload.care_notes,
        findings=payload.findings,
        observations=payload.observations,
    )
    db.add(consultation)
    visit = _latest_triage(db, patient_id)
    if visit is not None:
        record_service.advance(visit, "Under Consultation")
    db.commit()
    db.refresh(consultation)
    return consultation

@router.get("/patients/{patient_id}/consultations", response_model=List[ConsultationResponse])
def list_consultations(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("consultation.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    _open_patient(db, patient_id, hospital_id, current_user)
    return (
        db.query(Consultation)
        .filter(Consultation.patient_id == patient_id, Consultation.hospital_id == hospital_id)
        .order_by(Consultation.consultation_date.desc())
        .all()
    )

@router.post("/patients/{patient_id}/lab-requests", response_model=LabRequestResponse, status_code=status.HTTP_201_CREATED)
def request_lab_test(
    patient_id: str,
    payload: LabRequestCreateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("lab.request.create")),
    hospital_id: str = Depends(get_hospital_id),
):
    _open_patient(db, patient_id, hospital_id, current_user)
    doctor_name, doctor_specialty, doctor_id = _doctor_profile(db, current_user)
    test_type, test_code = payload.test_type, payload.test_code
    if payload.test_type_id is not None:
        catalog = _catalog_tests(db, hospital_id, [payload.test_type_id])[0]
        test_type, test_code = catalog.name, catalog.code
    lab_request = LabRequest(
        request_id=_generate_id(db, LabRequest.request_id, "LAB"),
        patient_id=patient_id,
        hospital_id=hospital_id,
        doctor_name=doctor_name,
        doctor_id=doctor_id,
        doctor_specialty=payload.doctor_specialty or doctor_specialty,
        test_type=test_type,
        test_description=payload.test_description,
        test_code=test_code,
        priority=payload.priority,
        status=TestStatus.REQUESTED,
        clinical_indication=payload.clinical_indication,
        relevant_patient_history=payload.relevant_patient_history,
        expected_completion_date=payload.expected_completion_date,
    )
    db.add(lab_request)
    db.commit()
    db.refresh(lab_request)
    return lab_request

def _catalog_tests(db: Session, hospital_id: str, ids: List[int]) -> List[LabTestType]:
    """The requested catalog tests, in the order given; 400 if any is unknown or inactive.
    Only the shared catalog and this hospital's own tests count (RLS also hides other hospitals')."""
    found = {
        t.id: t for t in db.query(LabTestType).filter(
            LabTestType.id.in_(ids), LabTestType.is_active == True,  # noqa: E712
            or_(LabTestType.hospital_id.is_(None), LabTestType.hospital_id == hospital_id),
        )
    }
    if len(found) != len(set(ids)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown lab test")
    return [found[i] for i in ids]


@router.post("/patients/{patient_id}/lab-requests/batch", response_model=List[LabRequestResponse],
             status_code=status.HTTP_201_CREATED)
def request_lab_tests(
    patient_id: str,
    payload: LabRequestBatchCreateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("lab.request.create")),
    hospital_id: str = Depends(get_hospital_id),
):
    """Order several tests at once (checkboxes in the doctor's form). All or nothing."""
    _open_patient(db, patient_id, hospital_id, current_user)
    doctor_name, doctor_specialty, doctor_id = _doctor_profile(db, current_user)
    tests = [(t.name, t.code) for t in _catalog_tests(db, hospital_id, payload.test_type_ids)]
    tests += [(name, None) for name in payload.other_tests]
    created = []
    for test_type, test_code in tests:
        lab_request = LabRequest(
            request_id=_generate_id(db, LabRequest.request_id, "LAB"),
            patient_id=patient_id,
            hospital_id=hospital_id,
            doctor_name=doctor_name,
            doctor_id=doctor_id,
            doctor_specialty=doctor_specialty,
            test_type=test_type,
            test_code=test_code,
            priority=payload.priority,
            status=TestStatus.REQUESTED,
            clinical_indication=payload.clinical_indication,
            relevant_patient_history=payload.relevant_patient_history,
        )
        db.add(lab_request)
        db.flush()  # so the next generated ID sees this one
        created.append(lab_request)
    db.commit()
    for lab_request in created:
        db.refresh(lab_request)
    return created


@router.get("/patients/{patient_id}/lab-requests", response_model=List[LabRequestResponse])
def list_patient_lab_requests(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("lab.request.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    _open_patient(db, patient_id, hospital_id, current_user)
    return (
        db.query(LabRequest)
        .filter(LabRequest.patient_id == patient_id, LabRequest.hospital_id == hospital_id)
        .order_by(LabRequest.requested_date.desc())
        .all()
    )

@router.get("/lab-results")
def my_lab_results(
    days: int = Query(14, ge=1, le=90),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("lab.result.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    """The doctor's "Results" tab: tests they asked for (or for their own patients), newest
    first, with what is still waiting; abnormal and critical results are flagged."""
    uid = current_user["user_id"]
    since = datetime.utcnow() - timedelta(days=days)
    own = db.query(Patient.patient_id).filter(Patient.hospital_id == hospital_id, Patient.primary_doctor_id == uid)
    requests = (
        db.query(LabRequest)
        .filter(LabRequest.hospital_id == hospital_id, LabRequest.requested_date >= since,
                or_(LabRequest.doctor_id == uid, LabRequest.patient_id.in_(own)))
        .order_by(LabRequest.requested_date.desc()).limit(300).all()
    )
    people = {p.patient_id: p for p in db.query(Patient).filter(
        Patient.patient_id.in_({r.patient_id for r in requests}))} if requests else {}
    rows = []
    for r in requests:
        res, p = r.result, people.get(r.patient_id)
        status_value = r.status.value if hasattr(r.status, "value") else str(r.status or "")
        rows.append({
            "request_id": r.request_id, "patient_id": r.patient_id,
            "patient_name": " ".join(filter(None, [p.first_name, p.last_name])) if p else r.patient_id,
            "test_type": r.test_type, "status": status_value, "requested_date": r.requested_date,
            "result_date": res.result_date if res else None, "result": res.result_data if res else None,
            "unit": res.result_unit if res else None, "abnormal_flag": res.abnormal_flag if res else None,
            "technician_name": res.technician_name if res else None,
        })
    rows.sort(key=lambda x: (x["result_date"] is None, -(x["result_date"] or x["requested_date"]).timestamp()))
    return {"results": rows, "waiting": sum(1 for x in rows if x["result_date"] is None),
            "abnormal": sum(1 for x in rows if (x["abnormal_flag"] or "").lower() in ("abnormal", "critical"))}


@router.get("/patients/{patient_id}/lab-results", response_model=List[LabResultResponse])
def list_lab_results(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("lab.result.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    _open_patient(db, patient_id, hospital_id, current_user)
    return (
        db.query(LabResult)
        .filter(LabResult.patient_id == patient_id, LabResult.hospital_id == hospital_id)
        .order_by(LabResult.result_date.desc())
        .all()
    )

@router.post("/patients/{patient_id}/assignments", response_model=AssignmentResponse, status_code=status.HTTP_201_CREATED)
def assign_staff_to_patient(
    patient_id: str,
    payload: AssignmentCreateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("assignment.create")),
    hospital_id: str = Depends(get_hospital_id),
):
    _open_patient(db, patient_id, hospital_id, current_user)
    assignment = assignment_service.create_assignment(
        db, hospital_id, current_user, patient_id, payload.staff_id,
        expected_role=payload.staff_role, specialty=payload.specialty,
        task_description=payload.task_description, care_instructions=payload.care_instructions,
        special_notes=payload.special_notes, start_date=payload.start_date, end_date=payload.end_date,
    )
    return assignment_service.serialize(assignment)

@router.get("/patients/{patient_id}/assignments", response_model=List[AssignmentResponse])
def list_assignments(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("assignment.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    _open_patient(db, patient_id, hospital_id, current_user)
    return (
        db.query(Assignment)
        .filter(Assignment.patient_id == patient_id, Assignment.hospital_id == hospital_id)
        .order_by(Assignment.assigned_date.desc())
        .all()
    )

def _safety_warnings(db: Session, patient, medicine: str, generic: Optional[str]) -> list:
    """Allergy, interaction and duplicate warnings for prescribing this medicine to this patient."""
    since = datetime.utcnow() - timedelta(days=60)
    current = [(p.medication_name, p.drug_generic_name) for p in db.query(Prescription).filter(
        Prescription.patient_id == patient.patient_id,
        Prescription.status.in_([PrescriptionStatus.ISSUED, PrescriptionStatus.DISPENSED]),
        Prescription.prescribed_date >= since)]
    return drug_safety.check(medicine, generic, drug_safety.allergy_list(patient.allergies), current)


@router.post("/patients/{patient_id}/prescriptions/check")
def check_prescription(
    patient_id: str,
    payload: PrescriptionCheckRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("prescription.create")),
    hospital_id: str = Depends(get_hospital_id),
):
    """Warnings before prescribing (shown in the form as the medicine is chosen)."""
    patient = _open_patient(db, patient_id, hospital_id, current_user)
    return {"warnings": [w.as_dict() for w in _safety_warnings(db, patient, payload.medication_name,
                                                               payload.drug_generic_name)]}


@router.post("/patients/{patient_id}/prescriptions", response_model=PrescriptionResponse, status_code=status.HTTP_201_CREATED)
def create_prescription(
    patient_id: str,
    payload: PrescriptionCreateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("prescription.create")),
    hospital_id: str = Depends(get_hospital_id),
):
    patient = _open_patient(db, patient_id, hospital_id, current_user)
    doctor_name, doctor_specialty, doctor_id = _doctor_profile(db, current_user)
    warnings = _safety_warnings(db, patient, payload.medication_name, payload.drug_generic_name)
    serious = [w for w in warnings if w.severity == "high"]
    reason = (payload.override_reason or "").strip()
    if serious and len(reason) < 5:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail={
            "message": "Safety warning: check before prescribing. To go on, give the reason.",
            "code": "prescription_safety", "warnings": [w.as_dict() for w in warnings]})
    precautions = payload.precautions
    if serious:
        note = "Prescribed despite warning: " + " | ".join(w.message for w in serious) + f" Reason: {reason}"
        precautions = f"{precautions}\n{note}" if precautions else note
    prescription = Prescription(
        prescription_id=_generate_id(db, Prescription.prescription_id, "PRX"),
        patient_id=patient_id,
        hospital_id=hospital_id,
        doctor_name=doctor_name,
        doctor_id=doctor_id,
        doctor_specialty=payload.doctor_specialty or doctor_specialty,
        medication_name=payload.medication_name,
        medication_code=payload.medication_code,
        drug_generic_name=payload.drug_generic_name,
        dose=payload.dose,
        dose_value=payload.dose_value,
        dose_unit=payload.dose_unit,
        route=payload.route,
        frequency=payload.frequency,
        custom_frequency=payload.custom_frequency,
        duration=payload.duration,
        total_quantity=payload.total_quantity,
        refills_allowed=payload.refills_allowed,
        instructions=payload.instructions,
        special_instructions=payload.special_instructions,
        clinical_indication=payload.clinical_indication,
        contraindications=payload.contraindications,
        side_effects=payload.side_effects,
        precautions=precautions,
        status=PrescriptionStatus.ISSUED,
        expiry_date=payload.expiry_date,
    )
    db.add(prescription)
    db.commit()
    db.refresh(prescription)
    if serious:
        AuditService.log_for_user(db, current_user, "PRESCRIPTION_SAFETY_OVERRIDE", f"/doctor/patients/{patient_id}/prescriptions",
                                  "POST", f"{prescription.prescription_id}: {reason[:200]}")
    return prescription

@router.get("/patients/{patient_id}/prescriptions", response_model=List[PrescriptionResponse])
def list_prescriptions(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("prescription.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    _open_patient(db, patient_id, hospital_id, current_user)
    return (
        db.query(Prescription)
        .filter(Prescription.patient_id == patient_id, Prescription.hospital_id == hospital_id)
        .order_by(Prescription.prescribed_date.desc())
        .all()
    )

@router.get("/patients/{patient_id}/report")
def patient_report(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("report.generate")),
    hospital_id: str = Depends(get_hospital_id),
):
    """A printable medical report (PDF) of the patient's record, generated by the doctor."""
    patient = _open_patient(db, patient_id, hospital_id, current_user)
    doctor_name, _, _ = _doctor_profile(db, current_user)
    hospital = db.query(Hospital).filter(Hospital.hospital_id == hospital_id).first()

    def rows(model, order_col):
        return db.query(model).filter(model.patient_id == patient_id, model.hospital_id == hospital_id) \
            .order_by(order_col.desc()).all()

    today = datetime.utcnow().date().isoformat()
    free_care = sorted({e.programme for e in db.query(FreeCareEnrolment).filter(
        FreeCareEnrolment.patient_id == patient_id, FreeCareEnrolment.hospital_id == hospital_id,
        FreeCareEnrolment.status == "Active") if not e.valid_until or e.valid_until >= today})
    pdf = build_patient_report(
        hospital_name=hospital.name if hospital else "Hospital",
        hospital_address=hospital.address if hospital else None,
        patient=patient,
        record=record_service.full_record(db, current_user, patient),
        consultations=rows(Consultation, Consultation.consultation_date),
        lab_requests=rows(LabRequest, LabRequest.requested_date),
        lab_results=rows(LabResult, LabResult.result_date),
        prescriptions=rows(Prescription, Prescription.prescribed_date),
        assignments=rows(Assignment, Assignment.assigned_date),
        free_care=free_care,
        author_name=doctor_name,
        author_role=ROLE_LABELS.get(current_user.get("role"), "Doctor"),
    )
    AuditService.log_for_user(db, current_user, "PATIENT_REPORT_GENERATED", f"/doctor/patients/{patient_id}/report",
                              "GET", f"Medical report for {patient_id}")
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{patient_id}-medical-report.pdf"'})
