"""
Consultation model for doctor's clinical findings and care notes
Implements US-06: Document clinical findings, observations, and care notes
"""

from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Enum as SQLEnum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum
from app.core.crypto import EncryptedText
from app.db.base import Base

class ConsultationType(str, enum.Enum):
    """Type of consultation"""
    INITIAL = "initial"
    FOLLOW_UP = "follow_up"
    EMERGENCY = "emergency"
    SPECIALIST = "specialist"

class ConsultationStatus(str, enum.Enum):
    """Consultation status"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CLOSED = "closed"

class Consultation(Base):
    """Consultation model for storing clinical findings and care notes"""
    __tablename__ = "consultations"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=True, index=True)
    doctor_name = Column(String(100), nullable=False)
    doctor_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True)
    doctor_specialty = Column(String(100), nullable=True)
    department_id = Column(String(50), ForeignKey("departments.department_id", ondelete="SET NULL"), nullable=True, index=True)
    consultation_type = Column(SQLEnum(ConsultationType), default=ConsultationType.INITIAL)
    status = Column(SQLEnum(ConsultationStatus), default=ConsultationStatus.PENDING)
    chief_complaint = Column(EncryptedText, nullable=True)
    history_of_present_illness = Column(EncryptedText, nullable=True)
    physical_examination = Column(EncryptedText, nullable=True)
    assessment = Column(EncryptedText, nullable=True)
    diagnosis = Column(EncryptedText, nullable=True)
    differential_diagnosis = Column(EncryptedText, nullable=True)
    treatment_plan = Column(EncryptedText, nullable=True)
    care_notes = Column(EncryptedText, nullable=True)
    findings = Column(EncryptedText, nullable=True)
    observations = Column(EncryptedText, nullable=True)
    
    # Timestamps
    consultation_date = Column(DateTime, server_default=func.now(), nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    patient = relationship("Patient", back_populates="consultations")
    doctor = relationship("User", foreign_keys="[Consultation.doctor_id]")
    department = relationship("Department", back_populates="consultations")

    def __repr__(self):
        return f"<Consultation {self.id}: {self.patient_id} - {self.consultation_type}>"