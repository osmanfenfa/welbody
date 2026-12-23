"""
Who may open a patient's clinical record (doctor routes, FHIR export).

With DOCTOR_ACCESS_SCOPE=care_team (the default) a doctor opens a record when the patient is
- waiting to be seen: no consultation yet and no primary doctor (the open queue), or
- in their care: primary doctor, an appointment, consultation, lab request or prescription by
  them, or a care assignment they made or were given, or
- covered by their own unexpired emergency ("break-glass") access.

Any other record answers 403 {code: care_team_only}; the doctor may then request emergency
access with a reason (POST /doctor/patients/{id}/emergency-access), which is audited and
raises an alert for the admin to review.
"""
from datetime import timedelta
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.appointment import Appointment
from app.models.assignment import Assignment
from app.models.break_glass import BreakGlassAccess
from app.models.consultation import Consultation
from app.models.lab import LabRequest
from app.models.patient import Patient
from app.models.prescription import Prescription
from app.services.auth_service import utcnow

CARE_TEAM_ROLES = {"DOCTOR", "ATTENDING_DOCTOR"}


def restricted(current_user: dict) -> bool:
    return settings.DOCTOR_ACCESS_SCOPE == "care_team" and current_user.get("role") in CARE_TEAM_ROLES


def _relationship(user_id: str, patient_id_col):
    """SQL condition: the user has a care relationship with the patient in patient_id_col."""
    def linked(model, *conds):
        return exists(select(1).where(model.patient_id == patient_id_col, *conds))

    return or_(
        linked(Appointment, Appointment.doctor_id == user_id),
        linked(Consultation, Consultation.doctor_id == user_id),
        linked(LabRequest, LabRequest.doctor_id == user_id),
        linked(Prescription, Prescription.doctor_id == user_id),
        linked(Assignment, or_(Assignment.staff_id == user_id, Assignment.assigning_doctor_id == user_id)),
    )


def waiting_condition():
    """SQL condition: the patient has not been seen by any doctor yet."""
    return and_(
        Patient.primary_doctor_id.is_(None),
        ~exists(select(1).where(Consultation.patient_id == Patient.patient_id)),
    )


def accessible_condition(user_id: str):
    """SQL condition on Patient for every record the user may open."""
    grant = exists(select(1).where(
        BreakGlassAccess.patient_id == Patient.patient_id,
        BreakGlassAccess.user_id == user_id,
        BreakGlassAccess.expires_at > utcnow(),
    ))
    return or_(Patient.primary_doctor_id == user_id, waiting_condition(), _relationship(user_id, Patient.patient_id), grant)


def access_reason(db: Session, current_user: dict, patient: Patient) -> Optional[str]:
    """How the user may open this record ("care_team", "waiting", "emergency", "role"), or None."""
    if not restricted(current_user):
        return "role"
    uid = current_user["user_id"]
    if patient.primary_doctor_id == uid:
        return "care_team"
    pid = patient.patient_id
    if db.query(_relationship(uid, pid)).scalar():
        return "care_team"
    if db.query(waiting_condition()).select_from(Patient).filter(Patient.id == patient.id).scalar():
        return "waiting"
    if active_grant(db, uid, pid):
        return "emergency"
    return None


def active_grant(db: Session, user_id: str, patient_id: str) -> Optional[BreakGlassAccess]:
    return (
        db.query(BreakGlassAccess)
        .filter(BreakGlassAccess.user_id == user_id, BreakGlassAccess.patient_id == patient_id,
                BreakGlassAccess.expires_at > utcnow())
        .order_by(BreakGlassAccess.expires_at.desc())
        .first()
    )


def require_access(db: Session, current_user: dict, patient: Patient) -> str:
    reason = access_reason(db, current_user, patient)
    if reason is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "care_team_only",
                "message": "This patient is not in your care. In an emergency you can open the record by giving a reason; the admin is notified.",
                "patient_id": patient.patient_id,
                "patient_name": " ".join(filter(None, [patient.first_name, patient.last_name])),
            },
        )
    return reason


def grant_emergency_access(db: Session, current_user: dict, patient: Patient, reason: str) -> BreakGlassAccess:
    grant = BreakGlassAccess(
        hospital_id=patient.hospital_id,
        user_id=current_user["user_id"],
        username=current_user["username"],
        patient_id=patient.patient_id,
        reason=reason,
        created_at=utcnow(),
        expires_at=utcnow() + timedelta(hours=settings.BREAK_GLASS_HOURS),
    )
    db.add(grant)
    db.commit()
    db.refresh(grant)
    return grant
