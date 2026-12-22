"""
Browsers where a staff member has signed in with their password.

Signing in with an ID card is accepted without a password only on a browser listed
here for that person; anywhere else the password is asked for once. The browser
holds a random secret in an httpOnly cookie, and only its SHA-256 hash is stored.
One browser (e.g. a shared ward tablet) can be trusted for several staff members.
"""
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from app.db.base import Base


class TrustedDevice(Base):
    __tablename__ = "trusted_devices"
    __table_args__ = (UniqueConstraint("device_hash", "user_id", name="uq_trusted_devices_device_user"),)

    id = Column(Integer, primary_key=True, index=True)
    device_hash = Column(String(64), nullable=False, index=True)
    user_id = Column(String(50), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=False, index=True)
    user_agent = Column(String(200), nullable=True)
    trusted_at = Column(DateTime, server_default=func.now(), nullable=False)
    last_used_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)
