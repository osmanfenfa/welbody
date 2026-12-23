from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.models.department import Department
from app.models.user import User
from app.schemas.department import (
    DepartmentCreate,
    DepartmentListResponse,
    DepartmentResponse,
    DepartmentUpdate,
)

router = APIRouter(prefix="/departments", tags=["departments"])


def _get_or_404(db: Session, department_id: str, hospital_id: str) -> Department:
    dept = db.query(Department).filter(Department.department_id == department_id, Department.hospital_id == hospital_id).first()
    if not dept:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    return dept


@router.get("", response_model=DepartmentListResponse)
def list_departments(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    active_only: bool = True,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("department.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    """List all departments. Accessible by all authenticated staff."""
    query = db.query(Department).filter(Department.hospital_id == hospital_id)
    if active_only:
        query = query.filter(Department.is_active == True)  # noqa: E712
    total = query.count()
    departments = query.order_by(Department.name).offset(skip).limit(limit).all()
    return {"departments": departments, "total": total}


@router.post("", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.department.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    """Create a new department. ADMIN only."""
    existing = db.query(Department).filter(Department.code == payload.code.upper(), Department.hospital_id == hospital_id).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Department code '{payload.code}' already exists")

    if payload.head_doctor_id:
        doctor = db.query(User).filter(User.user_id == payload.head_doctor_id, User.role == "DOCTOR", User.hospital_id == hospital_id).first()
        if not doctor:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Head doctor not found or is not a DOCTOR")

    dept = Department(
        department_id=f"DEPT-{uuid4().hex[:8].upper()}",
        name=payload.name,
        code=payload.code.upper(),
        description=payload.description,
        location=payload.location,
        phone=payload.phone,
        head_doctor_id=payload.head_doctor_id,
        hospital_id=hospital_id,
        is_active=True,
    )
    db.add(dept)
    db.commit()
    db.refresh(dept)
    return dept


@router.get("/{department_id}", response_model=DepartmentResponse)
def get_department(
    department_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("department.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    return _get_or_404(db, department_id, hospital_id)


@router.put("/{department_id}", response_model=DepartmentResponse)
def update_department(
    department_id: str,
    payload: DepartmentUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.department.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    """Update department details. ADMIN only."""
    dept = _get_or_404(db, department_id, hospital_id)

    if payload.head_doctor_id is not None:
        if payload.head_doctor_id:
            doctor = db.query(User).filter(User.user_id == payload.head_doctor_id, User.role == "DOCTOR", User.hospital_id == hospital_id).first()
            if not doctor:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Head doctor not found or is not a DOCTOR")
        dept.head_doctor_id = payload.head_doctor_id or None

    if payload.name is not None:
        dept.name = payload.name
    if payload.description is not None:
        dept.description = payload.description
    if payload.location is not None:
        dept.location = payload.location
    if payload.phone is not None:
        dept.phone = payload.phone
    if payload.is_active is not None:
        dept.is_active = payload.is_active

    db.commit()
    db.refresh(dept)
    return dept


@router.delete("/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_department(
    department_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.department.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    """Soft-delete (deactivate) a department. ADMIN only."""
    dept = _get_or_404(db, department_id, hospital_id)
    dept.is_active = False
    db.commit()
    return None


@router.get("/{department_id}/staff")
def list_department_staff(
    department_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.department.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    """List all users assigned to a department. ADMIN only."""
    _get_or_404(db, department_id, hospital_id)
    staff = db.query(User).filter(User.department_id == department_id, User.hospital_id == hospital_id, User.is_active == True).all()  # noqa: E712
    return {"staff": [{"user_id": u.user_id, "username": u.username, "full_name": u.full_name, "role": u.role} for u in staff], "total": len(staff)}


@router.put("/{department_id}/assign-staff/{user_id}", status_code=status.HTTP_200_OK)
def assign_staff_to_department(
    department_id: str,
    user_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.department.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    """Assign a staff member to a department. ADMIN only."""
    _get_or_404(db, department_id, hospital_id)
    user = db.query(User).filter(User.user_id == user_id, User.hospital_id == hospital_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.department_id = department_id
    db.commit()
    return {"message": f"User {user_id} assigned to department {department_id}"}
