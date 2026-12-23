"""Security alerts raised by app/services/monitor_service.py (spikes in failed sign-ins,
server errors, large data exports, emergency access). Shown to the hospital admin."""
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.sql import func

from app.db.base import Base


class SecurityAlert(Base):
    __tablename__ = "security_alerts"

    id = Column(Integer, primary_key=True, index=True)
    # NULL: a platform-wide alert (e.g. server errors), visible to no single hospital.
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=True, index=True)
    kind = Column(String(50), nullable=False, index=True)
    severity = Column(String(20), nullable=False)  # warning | critical
    message = Column(String(300), nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False, index=True)
    acknowledged_at = Column(DateTime, nullable=True)
    acknowledged_by = Column(String(100), nullable=True)
