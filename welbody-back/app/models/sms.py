"""Text messages sent by the system (critical results, appointment reminders), for the record."""
from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.sql import func

from app.db.base import Base
from app.models.operations import _hospital


class SmsMessage(Base):
    __tablename__ = "sms_messages"

    id = Column(Integer, primary_key=True, index=True)
    sms_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    to_number = Column(String(20), nullable=False)
    purpose = Column(String(30), nullable=False)          # alert, appointment_reminder
    body = Column(Text, nullable=False)
    dedupe_key = Column(String(150), nullable=True, unique=True)
    status = Column(String(20), nullable=False, default="Queued", server_default="Queued")  # Queued, Sent, Failed
    provider_ref = Column(String(100), nullable=True)
    error = Column(String(300), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    sent_at = Column(DateTime, nullable=True)
