from sqlalchemy import Column, String, Integer, DateTime, Text, Boolean, Enum as SQLEnum, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from app.core.crypto import EncryptedText
from app.db.base import Base

class ActivityType(str, enum.Enum):
    MEDICATION = "medication"
    VITALS = "vitals"
    PROCEDURE = "procedure"
    NOTE = "note"

class ActivityStatus(str, enum.Enum):
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"

class CareActivity(Base):
    __tablename__ = "care_activities"

    id = Column(Integer, primary_key=True, index=True)
    care_activity_id = Column(String(50), unique=True, index=True, nullable=False)
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=True, index=True)
    assignment_id = Column(String(50), ForeignKey("assignments.assignment_id", ondelete="SET NULL"), nullable=True, index=True)
    staff_name = Column(String(200), nullable=True)
    staff_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True)
    staff_role = Column(String(100), nullable=True)
    activity_type = Column(SQLEnum(ActivityType), default=ActivityType.NOTE)
    description = Column(Text, nullable=True)
    observations = Column(EncryptedText, nullable=True)
    findings = Column(EncryptedText, nullable=True)
    vital_signs_recorded = Column(EncryptedText, nullable=True)
    is_pre_operative = Column(Boolean, default=False)
    is_post_operative = Column(Boolean, default=False)
    procedure_type = Column(String(200), nullable=True)
    notes_for_next_shift = Column(EncryptedText, nullable=True)
    intervention_required = Column(Boolean, default=False)
    status = Column(SQLEnum(ActivityStatus), default=ActivityStatus.PLANNED)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    patient = relationship("Patient", back_populates="care_activities")
    assignment = relationship("Assignment", back_populates="care_activities")
    staff = relationship("User", foreign_keys="[CareActivity.staff_id]")

    def __repr__(self):
        return f"<CareActivity {self.care_activity_id} for {self.patient_id} status={self.status}>"
