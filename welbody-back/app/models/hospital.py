from sqlalchemy import Column, String, Integer, DateTime, Text, Boolean
from datetime import datetime
from app.db.base import Base


class Hospital(Base):
    __tablename__ = "hospitals"

    id = Column(Integer, primary_key=True, index=True)
    hospital_id = Column(String(50), unique=True, index=True, nullable=False)
    name = Column(String(200), nullable=False)
    address = Column(Text, nullable=True)
    phone = Column(String(50), nullable=True)
    email = Column(String(200), nullable=True)
    subscription_plan = Column(String(50), default="basic", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)  # kept equal to status == "active"
    # pending, active, rejected, suspended, deactivated (app/services/hospital_status.py)
    status = Column(String(20), default="active", server_default="active", nullable=False, index=True)
    status_reason = Column(String(500), nullable=True)
    status_changed_at = Column(DateTime, nullable=True)
    status_changed_by = Column(String(200), nullable=True)
    # Comma-separated feature keys the Super Admin switched off (app/core/features.py).
    disabled_features = Column(String(500), default="", server_default="", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f"<Hospital {self.hospital_id}: {self.name}>"
