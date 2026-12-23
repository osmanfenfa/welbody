"""The patient record beyond quick registration (sections in app/core/clinical_forms.py).

clinical_records: one row per section, for the patient (encounter_id = "") or for one visit
(encounter_id = the triage id). The answers are JSON, encrypted at rest.
patient_documents: referral letters, previous records, photos... encrypted at rest.
"""
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.sql import func

from app.core.crypto import EncryptedBytes, EncryptedText
from app.db.base import Base


class ClinicalRecord(Base):
    __tablename__ = "clinical_records"
    __table_args__ = (UniqueConstraint("patient_id", "encounter_id", "section", name="uq_clinical_record_section"),)

    id = Column(Integer, primary_key=True, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_id = Column(String(50), nullable=False, default="", index=True)
    section = Column(String(40), nullable=False)
    data = Column(EncryptedText, nullable=False)
    updated_by_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    updated_by_name = Column(String(200), nullable=True)
    updated_by_role = Column(String(40), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class PatientDocument(Base):
    __tablename__ = "patient_documents"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_id = Column(String(50), nullable=True)
    document_type = Column(String(60), nullable=False)
    description = Column(Text, nullable=True)
    filename = Column(String(200), nullable=False)
    content_type = Column(String(100), nullable=False)
    size = Column(Integer, nullable=False)
    content = Column(EncryptedBytes, nullable=False)
    uploaded_by_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    uploaded_by_name = Column(String(200), nullable=True)
    uploaded_by_role = Column(String(40), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
