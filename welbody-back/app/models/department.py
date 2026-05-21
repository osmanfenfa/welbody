from sqlalchemy import Column, String, Integer, DateTime, Text, Boolean, ForeignKey, Index
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.base import Base


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    department_id = Column(String(50), unique=True, index=True, nullable=False)
    name = Column(String(100), nullable=False)
    code = Column(String(20), unique=True, nullable=False)   # e.g. CARD, NEURO, ORTHO
    description = Column(Text, nullable=True)
    location = Column(String(100), nullable=True)
    phone = Column(String(50), nullable=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=True, index=True)
    head_doctor_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    head_doctor = relationship("User", foreign_keys=[head_doctor_id])
    staff = relationship("User", back_populates="department", foreign_keys="[User.department_id]")
    patients = relationship("Patient", back_populates="department")
    consultations = relationship("Consultation", back_populates="department")
    appointments = relationship("Appointment", back_populates="department")

    def __repr__(self):
        return f"<Department {self.code}: {self.name}>"
