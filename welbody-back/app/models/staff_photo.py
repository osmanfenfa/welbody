"""
Staff photo for the ID card. Kept out of the users table so ordinary user queries
never load image bytes. The image is re-encoded on upload (see app/services/photo_service.py).
"""
from sqlalchemy import Column, DateTime, ForeignKey, LargeBinary, String
from sqlalchemy.sql import func

from app.db.base import Base


class StaffPhoto(Base):
    __tablename__ = "staff_photos"

    user_id = Column(String(50), ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=False, index=True)
    content = Column(LargeBinary, nullable=False)
    mime_type = Column(String(30), nullable=False, default="image/jpeg")
    updated_at = Column(DateTime, server_default=func.now(), nullable=False)
