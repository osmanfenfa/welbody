"""Care-team assignments across the hospital: ADMIN and DOCTOR assign nurses and surgeons."""
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.models.assignment import Assignment, AssignmentStatus, StaffRole
from app.services import assignment_service
from app.services.audit_service import AuditService

router = APIRouter(prefix="/care-assignments", tags=["assignments"])


class CareAssignmentCreate(BaseModel):
    patient_id: str
    staff_id: str
    specialty: Optional[str] = Field(None, max_length=100)
    task_description: Optional[str] = None
    care_instructions: Optional[str] = None
    special_notes: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class AssignmentStatusUpdate(BaseModel):
    status: Literal["active", "pending", "completed", "cancelled"]


@router.get("")
def list_assignments(
    patient_id: Optional[str] = None,
    staff_id: Optional[str] = None,
    staff_role: Optional[Literal["nurse", "surgeon"]] = None,
    status_filter: Optional[Literal["active", "pending", "completed", "cancelled"]] = Query(None, alias="status"),
    skip: int = 0,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("assignment.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    query = db.query(Assignment).options(joinedload(Assignment.patient)).filter(Assignment.hospital_id == hospital_id)
    if patient_id:
        query = query.filter(Assignment.patient_id == patient_id)
    if staff_id:
        query = query.filter(Assignment.staff_id == staff_id)
    if staff_role:
        query = query.filter(Assignment.staff_role == StaffRole(staff_role))
    if status_filter:
        query = query.filter(Assignment.status == AssignmentStatus(status_filter))
    total = query.count()
    rows = query.order_by(Assignment.assigned_date.desc(), Assignment.id.desc()).offset(skip).limit(limit).all()
    return {"total": total, "assignments": [assignment_service.serialize(a) for a in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_assignment(
    payload: CareAssignmentCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("assignment.create")),
    hospital_id: str = Depends(get_hospital_id),
):
    assignment = assignment_service.create_assignment(
        db, hospital_id, current_user, payload.patient_id, payload.staff_id,
        specialty=payload.specialty, task_description=payload.task_description,
        care_instructions=payload.care_instructions, special_notes=payload.special_notes,
        start_date=payload.start_date, end_date=payload.end_date,
    )
    AuditService.log_for_user(db, current_user, "ASSIGNMENT_CREATED", "/care-assignments", "POST",
                              f"Assigned {assignment.staff_id} ({assignment.staff_role.value}) to {assignment.patient_id}")
    return assignment_service.serialize(assignment)


@router.patch("/{assignment_id}/status")
def update_assignment_status(
    assignment_id: str,
    payload: AssignmentStatusUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("assignment.create")),
    hospital_id: str = Depends(get_hospital_id),
):
    assignment = db.query(Assignment).filter(
        Assignment.assignment_id == assignment_id, Assignment.hospital_id == hospital_id
    ).first()
    if not assignment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")
    if assignment.status in (AssignmentStatus.COMPLETED, AssignmentStatus.CANCELLED):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Assignment is already {assignment.status.value}")
    assignment.status = AssignmentStatus(payload.status)
    if assignment.status in (AssignmentStatus.COMPLETED, AssignmentStatus.CANCELLED) and not assignment.end_date:
        assignment.end_date = datetime.utcnow()
    db.commit()
    db.refresh(assignment)
    AuditService.log_for_user(db, current_user, "ASSIGNMENT_STATUS_UPDATED", f"/care-assignments/{assignment_id}/status",
                              "PATCH", f"{assignment_id} -> {payload.status}")
    return assignment_service.serialize(assignment)
