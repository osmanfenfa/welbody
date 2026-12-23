from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Enum as SQLEnum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum
from app.core.crypto import EncryptedText
from app.db.base import Base


class AppointmentStatus(str, enum.Enum):
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class AppointmentType(str, enum.Enum):
    CONSULTATION = "consultation"
    FOLLOW_UP = "follow_up"
    PROCEDURE = "procedure"
    EMERGENCY = "emergency"
    LAB = "lab"
    IMAGING = "imaging"


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    appointment_id = Column(String(50), unique=True, index=True, nullable=False)
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=True, index=True)
    doctor_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True)
    department_id = Column(String(50), ForeignKey("departments.department_id", ondelete="SET NULL"), nullable=True, index=True)
    appointment_type = Column(SQLEnum(AppointmentType), default=AppointmentType.CONSULTATION, nullable=False)
    status = Column(SQLEnum(AppointmentStatus), default=AppointmentStatus.SCHEDULED, nullable=False, index=True)
    scheduled_date = Column(DateTime, nullable=False, index=True)
    duration_minutes = Column(Integer, default=30, nullable=False)
    reason = Column(EncryptedText, nullable=True)
    notes = Column(EncryptedText, nullable=True)
    cancellation_reason = Column(Text, nullable=True)
    created_by = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    patient = relationship("Patient", back_populates="appointments")
    doctor = relationship("User", foreign_keys="[Appointment.doctor_id]")
    department = relationship("Department", back_populates="appointments")
    creator = relationship("User", foreign_keys="[Appointment.created_by]")

    @property
    def patient_name(self):
        return f"{self.patient.first_name} {self.patient.last_name or ''}".strip() if self.patient else None

    @property
    def doctor_name(self):
        return (self.doctor.full_name or self.doctor.username) if self.doctor else None

    def __repr__(self):
        return f"<Appointment {self.appointment_id}: {self.patient_id} with {self.doctor_id} on {self.scheduled_date}>"
