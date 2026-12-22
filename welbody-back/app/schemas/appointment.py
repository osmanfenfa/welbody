from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime, timezone
from app.models.appointment import AppointmentStatus, AppointmentType


def _naive_utc(v: datetime) -> datetime:
    """Store times as naive UTC, like every DateTime column. Browsers send '...Z' (aware) values."""
    if v.tzinfo is not None:
        v = v.astimezone(timezone.utc).replace(tzinfo=None)
    return v


class AppointmentCreate(BaseModel):
    patient_id: str
    doctor_id: str
    department_id: Optional[str] = None
    appointment_type: AppointmentType = AppointmentType.CONSULTATION
    scheduled_date: datetime
    duration_minutes: int = Field(default=30, ge=5, le=480)
    reason: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("scheduled_date")
    @classmethod
    def scheduled_date_must_be_future(cls, v: datetime) -> datetime:
        v = _naive_utc(v)
        if v <= datetime.utcnow():
            raise ValueError("Appointment must be scheduled in the future")
        return v


class AppointmentUpdate(BaseModel):
    appointment_type: Optional[AppointmentType] = None
    scheduled_date: Optional[datetime] = None
    duration_minutes: Optional[int] = Field(None, ge=5, le=480)
    reason: Optional[str] = None
    notes: Optional[str] = None
    doctor_id: Optional[str] = None
    department_id: Optional[str] = None

    @field_validator("scheduled_date")
    @classmethod
    def scheduled_date_must_be_future(cls, v: Optional[datetime]) -> Optional[datetime]:
        if v is None:
            return v
        v = _naive_utc(v)
        if v <= datetime.utcnow():
            raise ValueError("Appointment must be scheduled in the future")
        return v


class AppointmentStatusUpdate(BaseModel):
    status: AppointmentStatus
    cancellation_reason: Optional[str] = None


class AppointmentResponse(BaseModel):
    appointment_id: str
    patient_id: str
    patient_name: Optional[str] = None
    doctor_id: Optional[str] = None
    doctor_name: Optional[str] = None
    department_id: Optional[str] = None
    appointment_type: AppointmentType
    status: AppointmentStatus
    scheduled_date: datetime
    duration_minutes: int
    reason: Optional[str] = None
    notes: Optional[str] = None
    cancellation_reason: Optional[str] = None
    created_by: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AppointmentListResponse(BaseModel):
    appointments: list[AppointmentResponse]
    total: int
