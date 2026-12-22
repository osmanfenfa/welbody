"""
Catalog of laboratory tests a doctor can order.

Rows with hospital_id NULL are the shared catalog every hospital sees (seeded by
migration 0004). A hospital's admin can add its own tests, visible only to that hospital.
"""
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, true
from sqlalchemy.sql import func

from app.db.base import Base


class LabTestType(Base):
    __tablename__ = "lab_test_types"
    __table_args__ = (UniqueConstraint("hospital_id", "code", name="uq_lab_test_types_hospital_code"),)

    id = Column(Integer, primary_key=True, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=True, index=True)
    code = Column(String(30), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    category = Column(String(60), nullable=False, index=True)
    specimen = Column(String(60), nullable=True)
    unit = Column(String(40), nullable=True)
    reference_range = Column(String(120), nullable=True)
    turnaround_hours = Column(Integer, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, server_default=true())
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    def __repr__(self) -> str:
        return f"<LabTestType {self.code}: {self.name}>"
