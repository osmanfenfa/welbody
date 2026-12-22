"""
Pickers for forms: who works here, and which patient is which.

These return only what a dropdown needs (names, roles, IDs), never contact details
or clinical data, so roles that cannot read patient records or the staff admin list
can still book appointments and assign care teams.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.core.security import SYSTEM_ROLES, normalize_role
from app.models.department import Department
from app.models.patient import Patient
from app.models.user import User

router = APIRouter(prefix="/directory", tags=["directory"])


@router.get("/staff")
def list_staff(
    role: Optional[str] = Query(None, description="One role, or several separated by commas, e.g. NURSE,SURGEON"),
    q: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("staff.directory.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    query = db.query(User).filter(User.hospital_id == hospital_id, User.is_active == True)  # noqa: E712
    if role:
        roles = [normalize_role(r) for r in role.split(",") if r.strip()]
        if any(r not in SYSTEM_ROLES for r in roles):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role filter")
        query = query.filter(User.role.in_(roles))
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(or_(User.full_name.ilike(pattern), User.username.ilike(pattern)))
    users = query.order_by(User.full_name, User.username).limit(500).all()
    departments = {d.department_id: d.name for d in db.query(Department).filter(Department.hospital_id == hospital_id)}
    return {
        "staff": [
            {
                "user_id": u.user_id,
                "name": u.full_name or u.username,
                "username": u.username,
                "role": normalize_role(u.role),
                "department_id": u.department_id,
                "department_name": departments.get(u.department_id),
            }
            for u in users
        ]
    }


@router.get("/patients")
def lookup_patients(
    q: Optional[str] = None,
    limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("patient.lookup")),
    hospital_id: str = Depends(get_hospital_id),
):
    query = db.query(Patient).filter(Patient.hospital_id == hospital_id)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(or_(
            Patient.patient_id.ilike(pattern), Patient.first_name.ilike(pattern),
            Patient.last_name.ilike(pattern), Patient.phone.ilike(pattern),
        ))
    patients = query.order_by(Patient.updated_at.desc()).limit(limit).all()
    return {
        "patients": [
            {
                "patient_id": p.patient_id,
                "name": f"{p.first_name} {p.last_name or ''}".strip(),
                "gender": p.gender,
                "date_of_birth": p.date_of_birth,
            }
            for p in patients
        ]
    }
