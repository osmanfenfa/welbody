"""
Reading and saving the patient record sections (app/core/clinical_forms.py).

Besides storing the answers, saving a section keeps the older fields the rest of the app
reads in step: vital signs and complaint on the triage row (doctor overview, FHIR export),
triage category and priority (queues, lab priority), allergies on the patient (prescribing).
It also moves the visit's status along: classified -> awaiting consultation, disposition ->
admitted / referred / discharged ...
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core import clinical_forms as cf
from app.core.security import has_permissions
from app.models.clinical_record import ClinicalRecord
from app.models.patient import Patient
from app.models.triage import Triage
from app.models.user import User
from app.services import triage_scoring

PATIENT_SCOPE = ""  # encounter_id for sections kept across visits

IDENTIFICATION_COLUMNS = {
    "identification_status": "identification_status", "first_name": "first_name", "middle_name": "middle_name",
    "last_name": "last_name", "sex": "gender", "date_of_birth": "date_of_birth", "age": "age",
    "age_unit": "age_unit", "patient_type": "patient_type", "hospital_number": "hospital_number",
    "card_number": "card_number", "phone": "phone", "address": "address",
}
# Older records used single letters.
_SEX = {"M": "Male", "F": "Female", "m": "Male", "f": "Female", "male": "Male", "female": "Female"}


def display_sex(value: Optional[str]) -> Optional[str]:
    return _SEX.get(value or "", value)


def staff_name(db: Session, current_user: dict) -> str:
    user = db.query(User).filter(User.user_id == current_user.get("user_id")).first()
    return (user.full_name or user.username) if user else current_user.get("username", "")


def may(current_user: dict, permissions: list[str]) -> bool:
    return any(has_permissions(current_user.get("role"), p) for p in permissions)


def encounter_number(triage_id: str) -> str:
    return "ENC-" + triage_id.split("-", 1)[1] if "-" in triage_id else "ENC-" + triage_id


def age_years(patient: Patient) -> Optional[float]:
    return triage_scoring.age_in_years(patient.age, patient.age_unit, patient.date_of_birth)


# ------------------------------------------------------------------ reading

def _rows(db: Session, patient_id: str) -> dict[tuple[str, str], ClinicalRecord]:
    rows = db.query(ClinicalRecord).filter(ClinicalRecord.patient_id == patient_id).all()
    return {(r.encounter_id, r.section): r for r in rows}


def _payload(row: Optional[ClinicalRecord]) -> Optional[dict]:
    if not row:
        return None
    try:
        data = json.loads(row.data)
    except (TypeError, ValueError):
        data = {}
    return {"data": data, "updated_by": row.updated_by_name, "updated_by_role": row.updated_by_role,
            "updated_at": row.updated_at}


def identification(patient: Patient, row: Optional[ClinicalRecord]) -> dict:
    extra = (_payload(row) or {}).get("data") or {}
    data = {**extra}
    for key, attr in IDENTIFICATION_COLUMNS.items():
        value = getattr(patient, attr, None)
        if key == "sex":
            value = display_sex(value)
        if value not in (None, ""):
            data[key] = value
    return data


def encounter_summary(t: Triage) -> dict:
    return {
        "encounter_id": t.triage_id,
        "encounter_number": t.encounter_number or encounter_number(t.triage_id),
        "status": t.status or "Awaiting Consultation",
        "category": t.category,
        "colour": cf.triage_colour(t.category),
        "acuity": t.acuity,
        "tews": t.tews_score,
        "arrival_type": t.arrival_type,
        "disposition": t.disposition,
        "triaged_by": t.nurse_name,
        "created_at": t.created_at,
        "updated_at": t.updated_at,
    }


def patient_header(patient: Patient) -> dict:
    name = " ".join(filter(None, [patient.first_name, patient.middle_name, patient.last_name]))
    return {
        "patient_id": patient.patient_id,
        "name": name,
        "first_name": patient.first_name,
        "middle_name": patient.middle_name,
        "last_name": patient.last_name,
        "sex": display_sex(patient.gender),
        "date_of_birth": patient.date_of_birth,
        "age": patient.age,
        "age_unit": patient.age_unit,
        "age_years": age_years(patient),
        "identification_status": patient.identification_status or "Identified",
        "hospital_number": patient.hospital_number,
        "card_number": patient.card_number,
        "phone": patient.phone,
        "registered_by": patient.registered_by_name,
        "created_at": patient.created_at,
    }


def full_record(db: Session, current_user: dict, patient: Patient, clinical: bool = True) -> dict:
    """Everything the caller may read. Admins (clinical=False) get only the sections their
    permissions allow: identification, contacts, payment, and the visits without clinical detail."""
    rows = _rows(db, patient.patient_id)
    readable = [s for s in cf.SECTIONS if may(current_user, s["read"])]
    patient_sections: dict[str, Any] = {}
    for s in readable:
        if s["scope"] != "patient":
            continue
        row = rows.get((PATIENT_SCOPE, s["key"]))
        if s["key"] == "identification":
            meta = _payload(row) or {}
            patient_sections["identification"] = {**meta, "data": identification(patient, row)}
        elif row:
            patient_sections[s["key"]] = _payload(row)

    visits = (db.query(Triage).filter(Triage.patient_id == patient.patient_id)
              .order_by(Triage.created_at.desc(), Triage.id.desc()).all())
    encounters = []
    for t in visits:
        item = encounter_summary(t)
        if clinical:
            item["sections"] = {
                s["key"]: _payload(rows[(t.triage_id, s["key"])])
                for s in readable if s["scope"] == "visit" and (t.triage_id, s["key"]) in rows
            }
        encounters.append(item)

    return {
        "patient": patient_header(patient),
        "sections": patient_sections,
        "encounters": encounters,
        "can_edit": [s["key"] for s in cf.SECTIONS if may(current_user, s["edit"])],
    }


# ------------------------------------------------------------------ saving

def _owner(db: Session, patient: Patient, sec: dict, encounter_id: Optional[str]) -> tuple[str, Optional[Triage]]:
    if sec["scope"] == "patient":
        return PATIENT_SCOPE, None
    if not encounter_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This section belongs to a visit")
    visit = db.query(Triage).filter(Triage.triage_id == encounter_id,
                                    Triage.patient_id == patient.patient_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found")
    return visit.triage_id, visit


def _store(db: Session, current_user: dict, patient: Patient, owner: str, key: str, data: Any) -> ClinicalRecord:
    row = db.query(ClinicalRecord).filter(ClinicalRecord.patient_id == patient.patient_id,
                                          ClinicalRecord.encounter_id == owner,
                                          ClinicalRecord.section == key).first()
    if not row:
        row = ClinicalRecord(hospital_id=patient.hospital_id, patient_id=patient.patient_id,
                             encounter_id=owner, section=key)
        db.add(row)
    row.data = json.dumps(data, ensure_ascii=False)
    row.updated_by_id = current_user.get("user_id")
    row.updated_by_name = staff_name(db, current_user)
    row.updated_by_role = current_user.get("role")
    row.updated_at = datetime.utcnow()
    return row


def _current(db: Session, patient_id: str, owner: str, key: str) -> Any:
    row = db.query(ClinicalRecord).filter(ClinicalRecord.patient_id == patient_id,
                                          ClinicalRecord.encounter_id == owner,
                                          ClinicalRecord.section == key).first()
    return (_payload(row) or {}).get("data")


def _require_edit(current_user: dict, sec: dict) -> None:
    if not may(current_user, sec["edit"]):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail=f"Your role cannot change {sec['title'].lower()}")


def set_category(visit: Triage, category: Optional[str], tews: Optional[int] = None) -> None:
    if not category:
        return
    visit.category = category
    visit.acuity = cf.TRIAGE_ACUITY.get(category)
    visit.priority = cf.triage_priority(category)
    if tews is not None:
        visit.tews_score = tews


def advance(visit: Triage, new_status: str) -> None:
    """Move a visit forward. A closed visit (admitted, discharged...) is not reopened here."""
    current = visit.status or "Awaiting Triage"
    if current not in cf.OPEN_STATUSES and new_status in cf.OPEN_STATUSES:
        return
    order = cf.OPEN_STATUSES
    if current in order and new_status in order and order.index(new_status) < order.index(current):
        return
    visit.status = new_status
    visit.updated_at = datetime.utcnow()


def mirror_visit(db: Session, patient: Patient, visit: Triage, key: str, data: dict) -> None:
    if key == "vitals":
        legacy: dict[str, Any] = {}
        if data.get("systolic") and data.get("diastolic"):
            legacy["blood_pressure"] = f"{data['systolic']}/{data['diastolic']}"
        for src, dst in (("pulse", "heart_rate"), ("temperature", "temperature"), ("spo2", "oxygen_saturation"),
                         ("respiratory_rate", "respiratory_rate"), ("weight", "weight"), ("height", "height")):
            if data.get(src) is not None:
                legacy[dst] = data[src]
        visit.vital_signs = json.dumps(legacy) if legacy else None
        tews, _ = triage_scoring.tews(data)
        years = age_years(patient)
        if tews is not None and (years is None or years >= 12):
            visit.tews_score = tews
    elif key == "assessment":
        try:
            old = json.loads(visit.assessment_notes or "{}")
            old = old if isinstance(old, dict) else {}
        except ValueError:
            old = {}
        old["complaints"] = data.get("presenting_complaint")
        old["triage_notes"] = data.get("notes")
        visit.assessment_notes = json.dumps(old)
    elif key == "visit":
        visit.arrival_type = data.get("arrival_type")
    elif key == "classification":
        set_category(visit, data.get("category"), data.get("score"))
        advance(visit, "Awaiting Consultation")
    elif key == "disposition":
        visit.disposition = data.get("disposition")
        closed = cf.DISPOSITION_STATUS.get(data.get("disposition"))
        if closed:
            visit.status = closed
            visit.updated_at = datetime.utcnow()
        else:
            advance(visit, "Awaiting Consultation")
    if key in ("assessment", "vitals", "danger_signs", "symptoms", "visit") and (visit.status or "") == "Awaiting Triage":
        advance(visit, "Triage in Progress")
    visit.updated_at = datetime.utcnow()


def _mirror_patient(patient: Patient, key: str, data: Any) -> None:
    if key == "allergies":
        active = [a for a in data if a.get("status") != "Inactive"]
        summary = "; ".join(
            a["allergen"] + (f" ({a['severity']})" if a.get("severity") else "") for a in active
        )
        patient.allergies = summary or None
    patient.updated_at = datetime.utcnow()


def save_form(db: Session, current_user: dict, patient: Patient, key: str, data: Any,
              encounter_id: Optional[str] = None) -> dict:
    sec = cf.section(key)
    if sec["kind"] != "form":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Use the items endpoints for this list")
    _require_edit(current_user, sec)
    clean = cf.clean(sec, data)
    owner, visit = _owner(db, patient, sec, encounter_id)

    if key == "identification":
        for field_key, attr in IDENTIFICATION_COLUMNS.items():
            if field_key in clean:
                setattr(patient, attr, clean.pop(field_key))
            elif field_key not in ("first_name",):
                setattr(patient, attr, None)
        if not patient.first_name:
            patient.first_name = "Unidentified"
        patient.updated_at = datetime.utcnow()
    elif key == "vitals":
        if clean.get("weight") and clean.get("height"):
            clean["bmi"] = round(clean["weight"] / ((clean["height"] / 100) ** 2), 1)

    _store(db, current_user, patient, owner, key, clean)
    if visit is not None:
        mirror_visit(db, patient, visit, key, clean)
    else:
        _mirror_patient(patient, key, clean)
    return clean


def _list(db: Session, patient: Patient, owner: str, key: str) -> list:
    data = _current(db, patient.patient_id, owner, key)
    return data if isinstance(data, list) else []


def _after_list_change(db: Session, patient: Patient, visit: Optional[Triage], key: str, items: list) -> None:
    if visit is None:
        _mirror_patient(patient, key, items)
        return
    if key == "reassessments" and items:
        latest = items[-1]
        if latest.get("new_category"):
            set_category(visit, latest["new_category"])
    mirror_visit(db, patient, visit, key, {})


def add_item(db: Session, current_user: dict, patient: Patient, key: str, data: Any,
             encounter_id: Optional[str] = None) -> dict:
    sec = cf.section(key)
    if sec["kind"] != "list":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This section is a form")
    _require_edit(current_user, sec)
    owner, visit = _owner(db, patient, sec, encounter_id)
    item = cf.clean(sec, data)
    items = _list(db, patient, owner, key)
    if key == "reassessments" and visit is not None:
        item["previous_category"] = visit.category
        item["category_changed"] = "Yes" if item.get("new_category") and item["new_category"] != visit.category else "No"
    item.update({"id": secrets.token_hex(6), "recorded_by": staff_name(db, current_user),
                 "recorded_by_role": current_user.get("role"), "recorded_at": datetime.utcnow().isoformat() + "Z"})
    if len(items) >= 200:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This list is full")
    items.append(item)
    _store(db, current_user, patient, owner, key, items)
    _after_list_change(db, patient, visit, key, items)
    return item


def update_item(db: Session, current_user: dict, patient: Patient, key: str, item_id: str, data: Any,
                encounter_id: Optional[str] = None) -> dict:
    sec = cf.section(key)
    _require_edit(current_user, sec)
    owner, visit = _owner(db, patient, sec, encounter_id)
    items = _list(db, patient, owner, key)
    for i, old in enumerate(items):
        if old.get("id") == item_id:
            fresh = cf.clean(sec, data)
            kept = {k: old[k] for k in ("id", "recorded_by", "recorded_by_role", "recorded_at",
                                         "previous_category", "category_changed") if k in old}
            fresh.update(kept)
            fresh.update({"edited_by": staff_name(db, current_user), "edited_at": datetime.utcnow().isoformat() + "Z"})
            items[i] = fresh
            _store(db, current_user, patient, owner, key, items)
            _after_list_change(db, patient, visit, key, items)
            return fresh
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")


def delete_item(db: Session, current_user: dict, patient: Patient, key: str, item_id: str,
                encounter_id: Optional[str] = None) -> None:
    sec = cf.section(key)
    _require_edit(current_user, sec)
    owner, visit = _owner(db, patient, sec, encounter_id)
    items = _list(db, patient, owner, key)
    remaining = [x for x in items if x.get("id") != item_id]
    if len(remaining) == len(items):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    _store(db, current_user, patient, owner, key, remaining)
    _after_list_change(db, patient, visit, key, remaining)


def store_section(db: Session, current_user: dict, patient: Patient, visit: Triage, key: str, data: dict) -> None:
    """Save already-validated answers for a visit section (used by quick registration)."""
    if data:
        _store(db, current_user, patient, visit.triage_id, key, data)


def suggestion_for(db: Session, patient: Patient, visit: Triage) -> dict:
    def get(key: str) -> dict:
        data = _current(db, patient.patient_id, visit.triage_id, key)
        return data if isinstance(data, dict) else {}
    return triage_scoring.suggest(get("vitals"), get("danger_signs"), get("pregnancy"), get("paediatric"),
                                  age_years(patient))
