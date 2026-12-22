from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String

from app.db.base import Base


class RefreshToken(Base):
    """
    Server-side record of every refresh token issued.

    Tokens are rotated on each use. All tokens descended from one login share a
    family_id, so if an already-used token is presented again (a sign it was
    stolen) the whole family is revoked.
    """
    __tablename__ = "refresh_tokens"

    jti = Column(String(64), primary_key=True)
    family_id = Column(String(64), nullable=False, index=True)
    user_id = Column(String(50), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    replaced_by = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
