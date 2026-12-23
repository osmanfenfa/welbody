"""
Assigning nurses and surgeons to patients (only ADMIN and DOCTOR hold assignment.create).

The assignee is always picked by user ID and checked to be an active NURSE or SURGEON
of the same hospital; the role and name stored on the assignment come from that
account, never from the request.
"""
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import normalize_role
from app.models.assignment import Assignment, AssignmentStatus, StaffRole
from app.models.patient import Patient
from app.models.user import User

ASSIGNABLE_ROLES = {"NURSE": StaffRole.NURSE, "SURGEON": StaffRole.SURGEON}


def _new_assignment_id() -> str:
    return f"ASN-{datetime.utcnow():%Y%m%d}-{uuid4().hex[:6].upper()}"


def _naive_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is not None and value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def patient_name(patient: Optional[Patient]) -> Optional[str]:
    return f"{patient.first_name} {patient.last_name or ''}".strip() if patient else None


def serialize(assignment: Assignment, patient: Optional[Patient] = None) -> dict:
    return {
        "assignment_id": assignment.assignment_id,
        "patient_id": assignment.patient_id,
        "patient_name": patient_name(patient or assignment.patient),
        "staff_id": assignment.staff_id,
        "staff_name": assignment.staff_name,
        "staff_role": assignment.staff_role.value if assignment.staff_role else None,
        "specialty": assignment.specialty,
        "assigning_doctor": assignment.assigning_doctor,
        "assigning_doctor_id": assignment.assigning_doctor_id,
        "status": assignment.status.value if assignment.status else None,
        "task_description": assignment.task_description,
        "care_instructions": assignment.care_instructions,
        "special_notes": assignment.special_notes,
        "assigned_date": assignment.assigned_date,
        "start_date": assignment.start_date,
        "end_date": assignment.end_date,
    }


def create_assignment(
    db: Session,
    hospital_id: str,
    current_user: dict,
    patient_id: str,
    staff_id: str,
    *,
    expected_role: Optional[str] = None,
    specialty: Optional[str] = None,
    task_description: Optional[str] = None,
    care_instructions: Optional[str] = None,
    special_notes: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> Assignment:
    start_date, end_date = _naive_utc(start_date), _naive_utc(end_date)
    patient = db.query(Patient).filter(Patient.patient_id == patient_id, Patient.hospital_id == hospital_id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    staff = db.query(User).filter(User.user_id == staff_id, User.hospital_id == hospital_id).first()
    staff_role = normalize_role(staff.role) if staff else None
    if not staff or not staff.is_active or staff_role not in ASSIGNABLE_ROLES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Pick an active nurse or surgeon from your hospital")
    if expected_role and normalize_role(expected_role) != staff_role:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"staff_id must be an active {expected_role.lower()} in your hospital")
    if start_date and end_date and end_date < start_date:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="end_date is before start_date")

    already = db.query(Assignment.id).filter(
        Assignment.hospital_id == hospital_id, Assignment.patient_id == patient_id,
        Assignment.staff_id == staff_id,
        Assignment.status.in_([AssignmentStatus.ACTIVE, AssignmentStatus.PENDING]),
    ).first()
    if already:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail=f"{staff.full_name or staff.username} is already assigned to this patient")

    assigner = db.query(User).filter(User.user_id == current_user["user_id"]).first()
    assignment = Assignment(
        assignment_id=_new_assignment_id(),
        patient_id=patient_id,
        hospital_id=hospital_id,
        staff_id=staff.user_id,
        staff_name=staff.full_name or staff.username,
        staff_role=ASSIGNABLE_ROLES[staff_role],
        specialty=specialty,
        assigning_doctor=(assigner.full_name or assigner.username) if assigner else current_user.get("username", "Unknown"),
        assigning_doctor_id=current_user["user_id"],
        status=AssignmentStatus.ACTIVE,
        task_description=task_description,
        care_instructions=care_instructions,
        special_notes=special_notes,
        start_date=start_date,
        end_date=end_date,
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    return assignment
