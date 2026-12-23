from sqlalchemy import Column, String, Integer, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from app.core.crypto import EncryptedText
from app.db.base import Base

class Triage(Base):
    __tablename__ = "triage"

    id = Column(Integer, primary_key=True, index=True)
    triage_id = Column(String(50), unique=True, index=True, nullable=False)
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=True, index=True)
    nurse_name = Column(String(100), nullable=True)
    nurse_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True)
    priority = Column(String(50), nullable=True)
    vital_signs = Column(EncryptedText, nullable=True)
    assessment_notes = Column(EncryptedText, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    patient = relationship("Patient", back_populates="triages")
    nurse = relationship("User", foreign_keys=[nurse_id])

    def __repr__(self):
        return f"<Triage {self.triage_id} for {self.patient_id} priority={self.priority}>"
