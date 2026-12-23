"""Replies to requests that carried an Idempotency-Key header. Offline devices resend
queued requests when the connection returns; a resend gets the stored reply instead
of creating the record twice."""
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from app.core.crypto import EncryptedText
from app.db.base import Base


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_idempotency_user_key"),)

    id = Column(Integer, primary_key=True, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(50), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    key = Column(String(100), nullable=False)
    endpoint = Column(String(255), nullable=False)
    status_code = Column(Integer, nullable=False)
    response_body = Column(EncryptedText, nullable=False)  # replies may contain patient data
    created_at = Column(DateTime, server_default=func.now(), nullable=False, index=True)
