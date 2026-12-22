"""The lab test catalog: doctors pick tests from it; an admin can add hospital-specific tests."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.models.lab_test_type import LabTestType
from app.services.audit_service import AuditService

router = APIRouter(prefix="/lab-catalog", tags=["lab-catalog"])


class LabTestTypeCreate(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=2, max_length=150)
    category: str = Field(min_length=2, max_length=60)
    specimen: Optional[str] = Field(None, max_length=60)
    unit: Optional[str] = Field(None, max_length=40)
    reference_range: Optional[str] = Field(None, max_length=120)
    turnaround_hours: Optional[int] = Field(None, ge=0, le=24 * 60)


class LabTestTypeUpdate(BaseModel):
    is_active: Optional[bool] = None
    name: Optional[str] = Field(None, min_length=2, max_length=150)
    category: Optional[str] = Field(None, min_length=2, max_length=60)
    specimen: Optional[str] = Field(None, max_length=60)
    unit: Optional[str] = Field(None, max_length=40)
    reference_range: Optional[str] = Field(None, max_length=120)
    turnaround_hours: Optional[int] = Field(None, ge=0, le=24 * 60)


def _visible(db: Session, hospital_id: str):
    return db.query(LabTestType).filter(or_(LabTestType.hospital_id.is_(None), LabTestType.hospital_id == hospital_id))


def _serialize(t: LabTestType) -> dict:
    return {
        "id": t.id, "code": t.code, "name": t.name, "category": t.category, "specimen": t.specimen,
        "unit": t.unit, "reference_range": t.reference_range, "turnaround_hours": t.turnaround_hours,
        "is_active": t.is_active, "is_custom": t.hospital_id is not None,
    }


@router.get("")
def list_tests(
    q: Optional[str] = None,
    category: Optional[str] = None,
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("lab.catalog.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    query = _visible(db, hospital_id)
    if not include_inactive:
        query = query.filter(LabTestType.is_active == True)  # noqa: E712
    if category:
        query = query.filter(LabTestType.category == category)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(or_(LabTestType.name.ilike(pattern), LabTestType.code.ilike(pattern)))
    tests = query.order_by(LabTestType.category, LabTestType.name).all()
    categories = sorted({t.category for t in tests})
    return {"total": len(tests), "categories": categories, "tests": [_serialize(t) for t in tests]}


@router.post("", status_code=status.HTTP_201_CREATED)
def add_test(
    payload: LabTestTypeCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("lab.catalog.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    code = payload.code.strip().upper()
    clash = _visible(db, hospital_id).filter(func.upper(LabTestType.code) == code).first()
    if clash:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Code {code} is already used by '{clash.name}'")
    test = LabTestType(hospital_id=hospital_id, **{**payload.model_dump(), "code": code}, is_active=True)
    db.add(test)
    db.commit()
    db.refresh(test)
    AuditService.log_for_user(db, current_user, "LAB_TEST_TYPE_CREATED", "/lab-catalog", "POST", f"Added lab test {code}")
    return _serialize(test)


@router.patch("/{test_id}")
def update_test(
    test_id: int,
    payload: LabTestTypeUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("lab.catalog.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    # Only the hospital's own tests can change; the shared catalog is maintained by migrations.
    test = db.query(LabTestType).filter(LabTestType.id == test_id, LabTestType.hospital_id == hospital_id).first()
    if not test:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Test not found (tests in the shared catalog cannot be edited)")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(test, field, value)
    db.commit()
    db.refresh(test)
    return _serialize(test)
