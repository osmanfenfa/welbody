from sqlalchemy import Column, String, Integer, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from app.core.crypto import EncryptedText
from app.db.base import Base

# Ordered workflow stages
WORKFLOW_STAGES = [
    "registered",       # just triaged — waiting for doctor
    "in_consultation",  # doctor is seeing the patient
    "awaiting_lab",     # lab tests requested, results pending
    "results_ready",    # lab results in — doctor needs to review + prescribe
    "prescribed",       # medication prescribed
    "treatment_active", # medication being administered
    "discharged",       # patient discharged
]


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(String(50), unique=True, index=True, nullable=False)
    first_name = Column(String(100), nullable=False)
    middle_name = Column(String(100), nullable=True)
    last_name = Column(String(100), nullable=True)
    age = Column(Integer, nullable=True)
    age_unit = Column(String(10), nullable=True)
    identification_status = Column(String(20), default="Identified", nullable=True)
    patient_type = Column(String(30), nullable=True)
    hospital_number = Column(String(50), nullable=True, index=True)
    card_number = Column(String(50), nullable=True, index=True)
    registered_by_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    registered_by_name = Column(String(200), nullable=True)
    date_of_birth = Column(String(50), nullable=True)
    gender = Column(String(20), nullable=True)
    phone = Column(String(50), nullable=True)
    address = Column(Text, nullable=True)
    allergies = Column(EncryptedText, nullable=True)
    notes = Column(EncryptedText, nullable=True)
    # workflow stage drives which roles see / act on this patient
    workflow_status = Column(String(50), default="registered", nullable=False, index=True)
    # primary doctor responsible for this patient
    primary_doctor_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=True, index=True)
    department_id = Column(String(50), ForeignKey("departments.department_id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    department = relationship("Department", back_populates="patients")
    primary_doctor = relationship("User", foreign_keys=[primary_doctor_id])
    triages = relationship("Triage", back_populates="patient", cascade="all, delete-orphan")
    consultations = relationship("Consultation", back_populates="patient", cascade="all, delete-orphan")
    lab_requests = relationship("LabRequest", back_populates="patient", cascade="all, delete-orphan")
    lab_results = relationship("LabResult", back_populates="patient", cascade="all, delete-orphan")
    prescriptions = relationship("Prescription", back_populates="patient", cascade="all, delete-orphan")
    assignments = relationship("Assignment", back_populates="patient", cascade="all, delete-orphan")
    care_activities = relationship("CareActivity", back_populates="patient", cascade="all, delete-orphan")
    appointments = relationship("Appointment", back_populates="patient", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Patient {self.patient_id}: {self.first_name} {self.last_name}>"
