"""Every member of staff who has worked on a patient, for the admin's patient page.

Lists who did what and when (registered, triaged, consulted, tested, prescribed, dispensed,
cared for, uploaded), never the clinical content, so the admin keeps no clinical access.
"""
from __future__ import annotations

import json

from sqlalchemy.orm import Session

from app.core import clinical_forms as cf
from app.models.assignment import Assignment
from app.models.care_activity import CareActivity
from app.models.clinical_record import ClinicalRecord, PatientDocument
from app.models.consultation import Consultation
from app.models.lab import LabRequest, LabResult
from app.models.patient import Patient
from app.models.prescription import Prescription
from app.models.triage import Triage
from app.models.user import User

ROLE_LABEL = {
    "TRIAGE": "Triage", "DOCTOR": "Doctor", "ATTENDING_DOCTOR": "Attending doctor", "NURSE": "Nurse",
    "SURGEON": "Surgeon", "LAB_TECHNICIAN": "Lab technician", "PHARMACIST": "Pharmacist", "ADMIN": "Admin",
}


def _role(value) -> str:
    raw = getattr(value, "value", value) or ""
    return ROLE_LABEL.get(str(raw).upper(), str(raw).title())


def _iso(at) -> str | None:
    """One sortable form for database times (naive UTC) and stored ISO strings."""
    if at is None:
        return None
    if hasattr(at, "isoformat"):
        return at.replace(tzinfo=None).isoformat(timespec="seconds") + "Z"
    return str(at)[:19] + "Z"


def involvement(db: Session, patient: Patient) -> list[dict]:
    pid = patient.patient_id
    users = {u.user_id: u for u in db.query(User).filter(User.hospital_id == patient.hospital_id).all()}
    events: list[dict] = []

    def add(user_id, name, role, action, at):
        user = users.get(user_id) if user_id else None
        events.append({
            "user_id": user_id,
            "name": (user.full_name or user.username) if user else (name or "Unknown"),
            "role": _role(user.role) if user else _role(role),
            "action": action,
            "at": _iso(at),
        })

    if patient.registered_by_id or patient.registered_by_name:
        add(patient.registered_by_id, patient.registered_by_name, "TRIAGE", "Registered the patient", patient.created_at)
    for t in db.query(Triage).filter(Triage.patient_id == pid):
        number = t.encounter_number or t.triage_id
        add(t.nurse_id, t.nurse_name, "TRIAGE", f"Triaged visit {number}", t.created_at)
    titles = {s["key"]: s["title"] for s in cf.SECTIONS}
    for r in db.query(ClinicalRecord).filter(ClinicalRecord.patient_id == pid):
        add(r.updated_by_id, r.updated_by_name, r.updated_by_role, f"Updated {titles.get(r.section, r.section).lower()}",
            r.updated_at)
        try:
            data = json.loads(r.data)
        except ValueError:
            data = None
        if isinstance(data, list) and r.section in ("interventions", "reassessments"):
            for item in data:
                label = "Performed an intervention" if r.section == "interventions" else "Reassessed the patient"
                add(None, item.get("recorded_by"), item.get("recorded_by_role"), label, item.get("recorded_at"))
    for c in db.query(Consultation).filter(Consultation.patient_id == pid):
        add(c.doctor_id, c.doctor_name, "DOCTOR", "Consultation", c.created_at)
    for lr in db.query(LabRequest).filter(LabRequest.patient_id == pid):
        add(lr.doctor_id, lr.doctor_name, "DOCTOR", "Ordered a lab test", lr.created_at)
    for res in db.query(LabResult).filter(LabResult.patient_id == pid):
        add(res.technician_id, res.technician_name, "LAB_TECHNICIAN", "Performed a lab test", res.created_at)
    for p in db.query(Prescription).filter(Prescription.patient_id == pid):
        add(p.doctor_id, p.doctor_name, "DOCTOR", "Prescribed medication", p.created_at)
        if p.dispensed_by_id or p.dispensed_by_name:
            add(p.dispensed_by_id, p.dispensed_by_name, "PHARMACIST", "Dispensed medication", p.dispensed_date)
    for a in db.query(Assignment).filter(Assignment.patient_id == pid):
        add(a.staff_id, a.staff_name, None, "Assigned to the patient's care", a.created_at)
        if a.assigning_doctor_id:
            add(a.assigning_doctor_id, None, "DOCTOR", "Assigned a nurse or surgeon", a.created_at)
    for ca in db.query(CareActivity).filter(CareActivity.patient_id == pid):
        add(ca.staff_id, ca.staff_name, None, "Recorded care", ca.created_at)
    for d in db.query(PatientDocument).filter(PatientDocument.patient_id == pid):
        add(d.uploaded_by_id, d.uploaded_by_name, d.uploaded_by_role, f"Uploaded {d.document_type.lower()}", d.created_at)

    events.sort(key=lambda e: e["at"] or "", reverse=True)

    people: dict[str, dict] = {}
    for e in events:
        key = e["user_id"] or e["name"]
        person = people.setdefault(key, {"name": e["name"], "role": e["role"], "actions": [], "last_at": e["at"]})
        person["actions"].append({"action": e["action"], "at": e["at"]})
    return list(people.values())
