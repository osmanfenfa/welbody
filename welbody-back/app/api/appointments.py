from uuid import uuid4
from typing import Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.core.dependencies import get_db, get_hospital_id, require_roles
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.patient import Patient
from app.models.user import User
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentListResponse,
    AppointmentResponse,
    AppointmentStatusUpdate,
    AppointmentUpdate,
)

router = APIRouter(prefix="/appointments", tags=["appointments"])

_BOOKING_ROLES = ("ADMIN", "DOCTOR", "TRIAGE")
_VIEW_ROLES = ("ADMIN", "DOCTOR", "NURSE", "SURGEON", "TRIAGE", "LAB_TECHNICIAN", "PHARMACIST")


def _get_or_404(db: Session, appointment_id: str, hospital_id: str) -> Appointment:
    appt = db.query(Appointment).filter(Appointment.appointment_id == appointment_id, Appointment.hospital_id == hospital_id).first()
    if not appt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
    return appt


def _check_conflict(db: Session, doctor_id: str, scheduled_date: datetime, duration_minutes: int, exclude_id: Optional[str] = None):
    """Raise 409 if the doctor already has an overlapping appointment."""
    end_time = scheduled_date + timedelta(minutes=duration_minutes)
    query = (
        db.query(Appointment)
        .filter(
            Appointment.doctor_id == doctor_id,
            Appointment.status.notin_([AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW]),
            Appointment.scheduled_date < end_time,
            (Appointment.scheduled_date + timedelta(minutes=30)) > scheduled_date,
        )
    )
    if exclude_id:
        query = query.filter(Appointment.appointment_id != exclude_id)
    conflict = query.first()
    if conflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Doctor already has an appointment at {conflict.scheduled_date.isoformat()} (ID: {conflict.appointment_id})",
        )


@router.post("", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
def create_appointment(
    payload: AppointmentCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles(*_BOOKING_ROLES)),
    hospital_id: str = Depends(get_hospital_id),
):
    """Book a new appointment. Accessible by ADMIN, DOCTOR, TRIAGE."""
    patient = db.query(Patient).filter(Patient.patient_id == payload.patient_id, Patient.hospital_id == hospital_id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    doctor = db.query(User).filter(User.user_id == payload.doctor_id, User.role == "DOCTOR", User.hospital_id == hospital_id, User.is_active == True).first()  # noqa: E712
    if not doctor:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Doctor not found or inactive")

    _check_conflict(db, payload.doctor_id, payload.scheduled_date, payload.duration_minutes)

    appt = Appointment(
        appointment_id=f"APT-{uuid4().hex[:8].upper()}",
        patient_id=payload.patient_id,
        hospital_id=hospital_id,
        doctor_id=payload.doctor_id,
        department_id=payload.department_id or doctor.department_id,
        appointment_type=payload.appointment_type,
        status=AppointmentStatus.SCHEDULED,
        scheduled_date=payload.scheduled_date,
        duration_minutes=payload.duration_minutes,
        reason=payload.reason,
        notes=payload.notes,
        created_by=current_user.get("user_id"),
    )
    db.add(appt)
    db.commit()
    db.refresh(appt)
    return appt


@router.get("", response_model=AppointmentListResponse)
def list_appointments(
    skip: int = 0,
    limit: int = 100,
    patient_id: Optional[str] = Query(None),
    doctor_id: Optional[str] = Query(None),
    department_id: Optional[str] = Query(None),
    appointment_type: Optional[AppointmentType] = Query(None),
    status_filter: Optional[AppointmentStatus] = Query(None, alias="status"),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles(*_VIEW_ROLES)),
    hospital_id: str = Depends(get_hospital_id),
):
    """List appointments with flexible filtering."""
    query = db.query(Appointment).filter(Appointment.hospital_id == hospital_id)

    if patient_id:
        query = query.filter(Appointment.patient_id == patient_id)
    if doctor_id:
        query = query.filter(Appointment.doctor_id == doctor_id)
    if department_id:
        query = query.filter(Appointment.department_id == department_id)
    if appointment_type:
        query = query.filter(Appointment.appointment_type == appointment_type)
    if status_filter:
        query = query.filter(Appointment.status == status_filter)
    if date_from:
        query = query.filter(Appointment.scheduled_date >= date_from)
    if date_to:
        query = query.filter(Appointment.scheduled_date <= date_to)

    # Doctors see only their own appointments
    role = current_user.get("role", "")
    if role == "DOCTOR":
        query = query.filter(Appointment.doctor_id == current_user.get("user_id"))

    total = query.count()
    appointments = query.order_by(Appointment.scheduled_date).offset(skip).limit(limit).all()
    return {"appointments": appointments, "total": total}


@router.get("/today", response_model=AppointmentListResponse)
def list_today_appointments(
    doctor_id: Optional[str] = Query(None),
    department_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles(*_VIEW_ROLES)),
    hospital_id: str = Depends(get_hospital_id),
):
    """List all appointments for today."""
    now = datetime.utcnow()
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_of_day = now.replace(hour=23, minute=59, second=59, microsecond=999999)

    query = db.query(Appointment).filter(
        Appointment.hospital_id == hospital_id,
        Appointment.scheduled_date >= start_of_day,
        Appointment.scheduled_date <= end_of_day,
        Appointment.status.notin_([AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW]),
    )

    role = current_user.get("role", "")
    if role == "DOCTOR":
        query = query.filter(Appointment.doctor_id == current_user.get("user_id"))
    elif doctor_id:
        query = query.filter(Appointment.doctor_id == doctor_id)

    if department_id:
        query = query.filter(Appointment.department_id == department_id)

    total = query.count()
    appointments = query.order_by(Appointment.scheduled_date).all()
    return {"appointments": appointments, "total": total}


@router.get("/{appointment_id}", response_model=AppointmentResponse)
def get_appointment(
    appointment_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles(*_VIEW_ROLES)),
    hospital_id: str = Depends(get_hospital_id),
):
    return _get_or_404(db, appointment_id, hospital_id)


@router.put("/{appointment_id}", response_model=AppointmentResponse)
def update_appointment(
    appointment_id: str,
    payload: AppointmentUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles(*_BOOKING_ROLES)),
    hospital_id: str = Depends(get_hospital_id),
):
    """Update appointment details. Only allowed when status is SCHEDULED or CONFIRMED."""
    appt = _get_or_404(db, appointment_id, hospital_id)

    if appt.status not in (AppointmentStatus.SCHEDULED, AppointmentStatus.CONFIRMED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot modify an appointment with status '{appt.status}'",
        )

    if payload.doctor_id is not None:
        doctor = db.query(User).filter(User.user_id == payload.doctor_id, User.role == "DOCTOR", User.is_active == True).first()  # noqa: E712
        if not doctor:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Doctor not found or inactive")
        appt.doctor_id = payload.doctor_id

    new_date = payload.scheduled_date or appt.scheduled_date
    new_duration = payload.duration_minutes or appt.duration_minutes
    if payload.scheduled_date or payload.doctor_id:
        _check_conflict(db, appt.doctor_id, new_date, new_duration, exclude_id=appointment_id)

    if payload.scheduled_date is not None:
        appt.scheduled_date = payload.scheduled_date
    if payload.duration_minutes is not None:
        appt.duration_minutes = payload.duration_minutes
    if payload.appointment_type is not None:
        appt.appointment_type = payload.appointment_type
    if payload.reason is not None:
        appt.reason = payload.reason
    if payload.notes is not None:
        appt.notes = payload.notes
    if payload.department_id is not None:
        appt.department_id = payload.department_id

    db.commit()
    db.refresh(appt)
    return appt


@router.patch("/{appointment_id}/status", response_model=AppointmentResponse)
def update_appointment_status(
    appointment_id: str,
    payload: AppointmentStatusUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_roles(*_BOOKING_ROLES)),
    hospital_id: str = Depends(get_hospital_id),
):
    """Update appointment status (confirm, cancel, mark no-show, complete)."""
    appt = _get_or_404(db, appointment_id, hospital_id)

    terminal = {AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED}
    if appt.status in terminal:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Appointment is already '{appt.status}' and cannot be changed",
        )

    if payload.status == AppointmentStatus.CANCELLED and not payload.cancellation_reason:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="cancellation_reason is required when cancelling")

    appt.status = payload.status
    if payload.cancellation_reason:
        appt.cancellation_reason = payload.cancellation_reason

    db.commit()
    db.refresh(appt)
    return appt
