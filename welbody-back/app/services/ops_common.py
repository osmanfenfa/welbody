"""Small helpers shared by the hospital-operations routers."""
from datetime import date, datetime, timezone
from typing import Optional
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import has_permissions
from app.models.assignment import Assignment, AssignmentStatus
from app.models.patient import Patient
from app.models.user import User
from app.services import access_service


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def today() -> str:
    return utcnow().date().isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:12].upper()}"


def me(db: Session, current_user: dict) -> User:
    user = db.query(User).filter(User.user_id == current_user["user_id"]).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account not found")
    return user


def display_name(user: User) -> str:
    return user.full_name or user.username


def staff_member(db: Session, hospital_id: str, user_id: str) -> User:
    user = db.query(User).filter(User.user_id == user_id, User.hospital_id == hospital_id, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff member not found")
    return user


def parse_date(value: Optional[str], field: str) -> Optional[str]:
    """Accept YYYY-MM-DD (as sent by a date picker); 422 naming the field otherwise."""
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail=f"{field}: use the date picker (YYYY-MM-DD)") from None


def is_admin(current_user: dict) -> bool:
    return current_user.get("role") == "ADMIN"


def patient_in_hospital(db: Session, hospital_id: str, patient_id: str) -> Patient:
    patient = db.query(Patient).filter(Patient.patient_id == patient_id, Patient.hospital_id == hospital_id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    return patient


def can_see_patient(db: Session, current_user: dict, patient: Patient) -> bool:
    """The same rules as the patient record: nurses and surgeons see the patients assigned
    to them; doctors their care team (when that rule is on); triage everyone."""
    role = current_user.get("role")
    if has_permissions(role, "patient.read"):
        return access_service.access_reason(db, current_user, patient) is not None
    if has_permissions(role, "patient.read.assigned"):
        return db.query(Assignment).filter(
            Assignment.patient_id == patient.patient_id, Assignment.staff_id == current_user["user_id"],
            Assignment.status == AssignmentStatus.ACTIVE).first() is not None
    return False


def require_patient(db: Session, current_user: dict, hospital_id: str, patient_id: str) -> Patient:
    patient = patient_in_hospital(db, hospital_id, patient_id)
    if not can_see_patient(db, current_user, patient):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This patient is not in your care")
    return patient


def patient_label(patient: Optional[Patient]) -> Optional[str]:
    if not patient:
        return None
    name = " ".join(filter(None, [patient.first_name, patient.middle_name, patient.last_name]))
    return name or patient.patient_id
