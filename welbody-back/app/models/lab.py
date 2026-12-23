"""
Laboratory models for test requests and results
"""
from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Enum as SQLEnum, Float
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum
from app.core.crypto import EncryptedText
from app.db.base import Base

class TestStatus(str, enum.Enum):
    """Status of laboratory test"""
    REQUESTED = "requested"
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"

class TestPriority(str, enum.Enum):
    """Priority level of test"""
    ROUTINE = "routine"
    URGENT = "urgent"
    EMERGENCY = "emergency"

class LabRequest(Base):
    """Laboratory test request model"""
    __tablename__ = "lab_requests"

    id = Column(Integer, primary_key=True, index=True)
    request_id = Column(String(50), unique=True, index=True, nullable=False)
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=True, index=True)
    doctor_name = Column(String(100), nullable=False)
    doctor_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True)
    doctor_specialty = Column(String(100), nullable=True)
    test_type = Column(String(100), nullable=False)  
    test_description = Column(Text, nullable=True)
    test_code = Column(String(50), nullable=True)
    priority = Column(SQLEnum(TestPriority), default=TestPriority.ROUTINE)
    status = Column(SQLEnum(TestStatus), default=TestStatus.REQUESTED)
    clinical_indication = Column(EncryptedText, nullable=True)
    relevant_patient_history = Column(EncryptedText, nullable=True)
    requested_date = Column(DateTime, server_default=func.now(), nullable=False)
    expected_completion_date = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
    
    patient = relationship("Patient", back_populates="lab_requests")
    doctor = relationship("User", foreign_keys="[LabRequest.doctor_id]")
    result = relationship("LabResult", back_populates="request", uselist=False, cascade="all, delete-orphan")

    def __repr__(self):
        return f"<LabRequest {self.request_id}: {self.test_type}>"

class LabResult(Base):
    """Laboratory test result model"""
    __tablename__ = "lab_results"

    id = Column(Integer, primary_key=True, index=True)
    result_id = Column(String(50), unique=True, index=True, nullable=False)
    request_id = Column(String(50), ForeignKey("lab_requests.request_id", ondelete="CASCADE"), nullable=False, index=True)
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=True, index=True)
    technician_name = Column(String(100), nullable=True)
    technician_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True)
    lab_name = Column(String(100), nullable=True)
    test_type = Column(String(100), nullable=False)
    result_status = Column(SQLEnum(TestStatus), default=TestStatus.COMPLETED)
    result_data = Column(EncryptedText, nullable=True) 
    result_numeric = Column(Float, nullable=True)  # Single numeric result if applicable
    result_unit = Column(String(50), nullable=True)  
    reference_range = Column(String(100), nullable=True)
    normal_range = Column(String(100), nullable=True)
    interpretation = Column(EncryptedText, nullable=True)
    abnormal_flag = Column(String(20), nullable=True)  # Normal, Abnormal, Critical
    comments = Column(EncryptedText, nullable=True)
    result_date = Column(DateTime, server_default=func.now(), nullable=False)
    completed_date = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
    
    patient = relationship("Patient", back_populates="lab_results")
    request = relationship("LabRequest", back_populates="result")
    technician = relationship("User", foreign_keys="[LabResult.technician_id]")

    def __repr__(self):
        return f"<LabResult {self.result_id}: {self.test_type}>"
