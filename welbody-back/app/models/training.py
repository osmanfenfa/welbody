"""Training courses that the admin sets for staff (doctors, nurses and others).

A course has materials in order: PDF and PowerPoint documents (kept in this database,
private to the hospital's staff), videos and pictures (on Cloudinary) and links. Each
person given the course has an enrolment; they mark each material done and then complete
the course, which adds a Training record (with expiry) to their licences and training.
Every table is per hospital (row-level security on PostgreSQL, migration 0009).
"""
from sqlalchemy import (Boolean, Column, DateTime, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint,
                        false)
from sqlalchemy.sql import func

from app.db.base import Base
from app.models.operations import USER_FK, _hospital

COURSE_FK = "training_courses.course_id"


class TrainingCourse(Base):
    __tablename__ = "training_courses"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    # Comma-separated roles that are given the course automatically (new staff included), or empty.
    audience = Column(String(300), nullable=False, default="", server_default="")
    mandatory = Column(Boolean, nullable=False, default=False, server_default=false())
    due_days = Column(Integer, nullable=True)          # days to finish, counted from when it is given
    validity_months = Column(Integer, nullable=True)   # the Training record expires after this
    status = Column(String(20), nullable=False, default="Draft", server_default="Draft", index=True)  # Draft, Published, Archived
    cover_public_id = Column(String(300), nullable=True)
    cover_version = Column(String(30), nullable=True)
    created_by_name = Column(String(200), nullable=True)
    published_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class TrainingMaterial(Base):
    __tablename__ = "training_materials"

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    course_id = Column(String(50), ForeignKey(COURSE_FK, ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, nullable=False, default=0, server_default="0")
    kind = Column(String(10), nullable=False)          # pdf, ppt, video, image, link
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    # Documents kept here
    filename = Column(String(200), nullable=True)
    content_type = Column(String(120), nullable=True)
    size = Column(Integer, nullable=True)
    content = Column(LargeBinary, nullable=True)
    # Cloudinary (video, image)
    public_id = Column(String(300), nullable=True)
    version = Column(String(30), nullable=True)
    file_format = Column(String(20), nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    # Link
    url = Column(String(1000), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)


class TrainingEnrolment(Base):
    __tablename__ = "training_enrolments"
    __table_args__ = (UniqueConstraint("course_id", "user_id", name="uq_training_enrolment"),)

    id = Column(Integer, primary_key=True, index=True)
    enrolment_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    course_id = Column(String(50), ForeignKey(COURSE_FK, ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(50), ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False, index=True)
    staff_name = Column(String(200), nullable=False)
    staff_role = Column(String(40), nullable=True)
    assigned_by_name = Column(String(200), nullable=True)
    due_on = Column(String(10), nullable=True, index=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    credential_id = Column(String(50), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)


class TrainingProgress(Base):
    """One material marked done by one enrolled person."""
    __tablename__ = "training_progress"
    __table_args__ = (UniqueConstraint("enrolment_id", "material_id", name="uq_training_progress"),)

    id = Column(Integer, primary_key=True, index=True)
    hospital_id = _hospital()
    enrolment_id = Column(String(50), ForeignKey("training_enrolments.enrolment_id", ondelete="CASCADE"),
                          nullable=False, index=True)
    material_id = Column(String(50), ForeignKey("training_materials.material_id", ondelete="CASCADE"),
                         nullable=False, index=True)
    done_at = Column(DateTime, server_default=func.now(), nullable=False)
