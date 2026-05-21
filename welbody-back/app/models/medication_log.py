from sqlalchemy import Column, String, Integer, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.base import Base


class MedicationLog(Base):
    """Records each time a medication is administered to a patient."""
    __tablename__ = "medication_logs"

    id = Column(Integer, primary_key=True, index=True)
    log_id = Column(String(50), unique=True, index=True, nullable=False)
    prescription_id = Column(String(50), ForeignKey("prescriptions.prescription_id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=True, index=True)
    administered_by = Column(String(100), nullable=False)
    administered_by_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True)
    administered_by_role = Column(String(50), nullable=True)
    dose_given = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    administered_at = Column(DateTime, server_default=func.now(), nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    patient = relationship("Patient")
    staff = relationship("User", foreign_keys=[administered_by_id])

    def __repr__(self):
        return f"<MedicationLog {self.log_id}: {self.prescription_id} by {self.administered_by}>"
