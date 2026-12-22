"""
Staff ID-card badges: the QR code on a printed card signs its holder in.

Only a SHA-256 hash of the badge secret is stored; the secret itself exists only
in the QR code. Printing a new card revokes the previous one, and an admin can
revoke a lost card at any time.
"""
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import func

from app.db.base import Base


class StaffBadge(Base):
    __tablename__ = "staff_badges"

    id = Column(Integer, primary_key=True, index=True)
    badge_id = Column(String(50), unique=True, index=True, nullable=False)
    user_id = Column(String(50), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), unique=True, nullable=False)
    issued_by = Column(String(50), nullable=True)
    issued_at = Column(DateTime, server_default=func.now(), nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    last_used_at = Column(DateTime, nullable=True)

    def __repr__(self) -> str:
        return f"<StaffBadge {self.badge_id} user={self.user_id}>"
