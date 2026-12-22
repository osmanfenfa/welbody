"""Complaints and suggestions staff send to their hospital's admin."""
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, false
from sqlalchemy.sql import func

from app.db.base import Base

FEEDBACK_CATEGORIES = ("complaint", "suggestion")
FEEDBACK_STATUSES = ("open", "in_review", "resolved", "dismissed")


class Feedback(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, index=True)
    feedback_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=False, index=True)
    # Kept even when anonymous, so the author can follow their own submission;
    # the admin view hides the author of anonymous feedback.
    user_id = Column(String(50), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True)
    submitted_by_name = Column(String(200), nullable=True)
    submitted_by_role = Column(String(50), nullable=True)
    is_anonymous = Column(Boolean, nullable=False, default=False, server_default=false())
    category = Column(String(20), nullable=False, index=True)
    subject = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="open", server_default="open", index=True)
    admin_response = Column(Text, nullable=True)
    responded_by = Column(String(200), nullable=True)
    responded_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    def __repr__(self) -> str:
        return f"<Feedback {self.feedback_id} {self.category}: {self.subject}>"
