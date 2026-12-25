"""Training courses that the admin sets for staff (doctors, nurses and others).

A course is made of modules in order; each module has its parts (PDF and PowerPoint
documents kept in this database, videos, audio and pictures on Cloudinary, links and
text) and may end with a quiz. A course may also have a final assessment.

The course says how it is completed (see app/services/training_rules.py, which enforces it):
how much must be done, whether every required module and quiz must be passed, whether a
practical sign-off or the admin's approval is needed, and whether a certificate is issued.
Each person given the course has an enrolment; finishing it adds a Training record (with
expiry) to their licences and training, and a numbered certificate anyone can verify.

Every table is per hospital (row-level security on PostgreSQL, migrations 0009 and 0010).
"""
from sqlalchemy import (Boolean, Column, DateTime, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint,
                        false, true)
from sqlalchemy.orm import deferred
from sqlalchemy.sql import func

from app.db.base import Base
from app.models.operations import USER_FK, _hospital

COURSE_FK = "training_courses.course_id"
ENROLMENT_FK = "training_enrolments.enrolment_id"

CATEGORIES = [
    "Clinical training", "Triage and emergency care", "Patient registration", "Infection prevention and control",
    "Patient safety", "Maternal and child health", "Medical records management", "Hospital information system",
    "Data protection and privacy", "Cybersecurity awareness", "Professional ethics",
    "Occupational health and safety", "Administrative training", "Refresher training",
]
LEVELS = ["Beginner", "Intermediate", "Advanced"]
COURSE_TYPES = ["Induction", "Refresher", "Professional development", "Other"]
UNLOCK = ["immediate", "after_previous", "scheduled"]


class TrainingCourse(Base):
    __tablename__ = "training_courses"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    title = Column(String(200), nullable=False)
    code = Column(String(30), nullable=True)
    category = Column(String(60), nullable=True)
    level = Column(String(20), nullable=True)
    course_type = Column(String(40), nullable=True)
    description = Column(Text, nullable=True)
    objectives = Column(Text, nullable=True)
    outcomes = Column(Text, nullable=True)
    tags = Column(String(300), nullable=True)
    duration_hours = Column(Integer, nullable=True)
    # Who gets it automatically (new staff included): everyone, or these roles / departments.
    all_staff = Column(Boolean, nullable=False, default=False, server_default=false())
    audience = Column(String(300), nullable=False, default="", server_default="")   # roles, comma-separated
    departments = Column(String(600), nullable=False, default="", server_default="")  # department ids
    mandatory = Column(Boolean, nullable=False, default=False, server_default=false())
    # Timeline
    starts_on = Column(String(10), nullable=True)      # cannot be opened before this day
    ends_on = Column(String(10), nullable=True)        # the latest deadline for everyone
    due_days = Column(Integer, nullable=True)          # days to finish, counted from when it is given
    enrol_by = Column(String(10), nullable=True)       # nobody is given it after this day
    grace_days = Column(Integer, nullable=False, default=0, server_default="0")
    prerequisites = Column(String(600), nullable=False, default="", server_default="")  # course ids
    # Progression and completion rules
    strict_order = Column(Boolean, nullable=False, default=True, server_default=true())   # parts in order
    completion_percent = Column(Integer, nullable=False, default=100, server_default="100")
    require_all_modules = Column(Boolean, nullable=False, default=True, server_default=true())
    require_assessments = Column(Boolean, nullable=False, default=True, server_default=true())
    require_practical = Column(Boolean, nullable=False, default=False, server_default=false())
    practical_notes = Column(Text, nullable=True)      # what the supervisor checks
    require_approval = Column(Boolean, nullable=False, default=False, server_default=false())
    # Certificate
    certificate = Column(Boolean, nullable=False, default=True, server_default=true())
    validity_months = Column(Integer, nullable=True)   # the Training record and certificate expire after this
    signatory_name = Column(String(200), nullable=True)
    signatory_title = Column(String(200), nullable=True)

    status = Column(String(20), nullable=False, default="Draft", server_default="Draft", index=True)
    # Draft, Published, Unpublished (hidden for now), Archived
    cover_public_id = Column(String(300), nullable=True)
    cover_version = Column(String(30), nullable=True)
    created_by_name = Column(String(200), nullable=True)
    updated_by_name = Column(String(200), nullable=True)
    published_by_name = Column(String(200), nullable=True)
    published_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class TrainingModule(Base):
    __tablename__ = "training_modules"

    id = Column(Integer, primary_key=True, index=True)
    module_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    course_id = Column(String(50), ForeignKey(COURSE_FK, ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, nullable=False, default=0, server_default="0")
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    objectives = Column(Text, nullable=True)
    est_minutes = Column(Integer, nullable=True)
    mandatory = Column(Boolean, nullable=False, default=True, server_default=true())
    unlock = Column(String(20), nullable=False, default="after_previous", server_default="after_previous")
    opens_on = Column(String(10), nullable=True)       # for unlock == "scheduled"
    status = Column(String(20), nullable=False, default="Published", server_default="Published")  # Draft, Published
    created_by_name = Column(String(200), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class TrainingMaterial(Base):
    __tablename__ = "training_materials"

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    course_id = Column(String(50), ForeignKey(COURSE_FK, ondelete="CASCADE"), nullable=False, index=True)
    module_id = Column(String(50), ForeignKey("training_modules.module_id", ondelete="CASCADE"), nullable=True, index=True)
    position = Column(Integer, nullable=False, default=0, server_default="0")
    kind = Column(String(10), nullable=False)          # pdf, ppt, video, audio, image, link, text
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    body = Column(Text, nullable=True)                 # kind == "text"
    mandatory = Column(Boolean, nullable=False, default=True, server_default=true())
    allow_download = Column(Boolean, nullable=False, default=True, server_default=true())
    est_minutes = Column(Integer, nullable=True)
    # Documents kept here
    filename = Column(String(200), nullable=True)
    content_type = Column(String(120), nullable=True)
    size = Column(Integer, nullable=True)
    # Deferred: read only when the file itself is sent, not every time the course is listed.
    content = deferred(Column(LargeBinary, nullable=True))
    # Cloudinary (video, audio, image)
    public_id = Column(String(300), nullable=True)
    version = Column(String(30), nullable=True)
    file_format = Column(String(20), nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    # Link
    url = Column(String(1000), nullable=True)
    created_by_name = Column(String(200), nullable=True)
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
    department_id = Column(String(50), nullable=True)
    enrol_type = Column(String(20), nullable=False, default="Automatic", server_default="Automatic")  # or Manual
    assigned_by_name = Column(String(200), nullable=True)
    # Enrolled, In progress, Awaiting approval, Completed, Withdrawn (Overdue is worked out)
    status = Column(String(20), nullable=False, default="Enrolled", server_default="Enrolled", index=True)
    due_on = Column(String(10), nullable=True, index=True)
    started_at = Column(DateTime, nullable=True)
    submitted_at = Column(DateTime, nullable=True)     # all requirements met (approval may follow)
    completed_at = Column(DateTime, nullable=True)
    withdrawn_at = Column(DateTime, nullable=True)
    practical_signed_by_name = Column(String(200), nullable=True)
    practical_signed_at = Column(DateTime, nullable=True)
    practical_result = Column(Text, nullable=True)
    approved_by_name = Column(String(200), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    final_score = Column(Integer, nullable=True)       # percent, of the final assessment (or the quiz average)
    notes = Column(Text, nullable=True)                # the admin's
    credential_id = Column(String(50), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)


class TrainingProgress(Base):
    """One material marked done by one enrolled person."""
    __tablename__ = "training_progress"
    __table_args__ = (UniqueConstraint("enrolment_id", "material_id", name="uq_training_progress"),)

    id = Column(Integer, primary_key=True, index=True)
    hospital_id = _hospital()
    enrolment_id = Column(String(50), ForeignKey(ENROLMENT_FK, ondelete="CASCADE"), nullable=False, index=True)
    material_id = Column(String(50), ForeignKey("training_materials.material_id", ondelete="CASCADE"),
                         nullable=False, index=True)
    done_at = Column(DateTime, server_default=func.now(), nullable=False)


class TrainingOpen(Base):
    """When a person first opened a part: a video cannot be marked done before most of it could be watched."""
    __tablename__ = "training_opens"
    __table_args__ = (UniqueConstraint("enrolment_id", "material_id", name="uq_training_open"),)

    id = Column(Integer, primary_key=True, index=True)
    hospital_id = _hospital()
    enrolment_id = Column(String(50), ForeignKey(ENROLMENT_FK, ondelete="CASCADE"), nullable=False, index=True)
    material_id = Column(String(50), ForeignKey("training_materials.material_id", ondelete="CASCADE"),
                         nullable=False, index=True)
    opened_at = Column(DateTime, server_default=func.now(), nullable=False)


class TrainingAssessment(Base):
    """A quiz at the end of a module (module_id set) or the course's final assessment (module_id empty)."""
    __tablename__ = "training_assessments"

    id = Column(Integer, primary_key=True, index=True)
    assessment_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    course_id = Column(String(50), ForeignKey(COURSE_FK, ondelete="CASCADE"), nullable=False, index=True)
    module_id = Column(String(50), ForeignKey("training_modules.module_id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(200), nullable=False)
    instructions = Column(Text, nullable=True)
    pass_mark = Column(Integer, nullable=False, default=70, server_default="70")   # percent
    max_attempts = Column(Integer, nullable=True)      # empty: unlimited
    time_limit_minutes = Column(Integer, nullable=True)
    shuffle_questions = Column(Boolean, nullable=False, default=True, server_default=true())
    shuffle_options = Column(Boolean, nullable=False, default=True, server_default=true())
    show_answers = Column(Boolean, nullable=False, default=True, server_default=true())
    mandatory = Column(Boolean, nullable=False, default=True, server_default=true())
    created_by_name = Column(String(200), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)


class TrainingQuestion(Base):
    __tablename__ = "training_questions"

    id = Column(Integer, primary_key=True, index=True)
    question_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    assessment_id = Column(String(50), ForeignKey("training_assessments.assessment_id", ondelete="CASCADE"),
                           nullable=False, index=True)
    position = Column(Integer, nullable=False, default=0, server_default="0")
    kind = Column(String(12), nullable=False)          # single, multiple, true_false
    text = Column(Text, nullable=False)
    options = Column(Text, nullable=False)             # JSON list of strings
    correct = Column(Text, nullable=False)             # JSON list of option indexes
    marks = Column(Integer, nullable=False, default=1, server_default="1")
    explanation = Column(Text, nullable=True)


class TrainingAttempt(Base):
    __tablename__ = "training_attempts"

    id = Column(Integer, primary_key=True, index=True)
    attempt_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    enrolment_id = Column(String(50), ForeignKey(ENROLMENT_FK, ondelete="CASCADE"), nullable=False, index=True)
    assessment_id = Column(String(50), ForeignKey("training_assessments.assessment_id", ondelete="CASCADE"),
                           nullable=False, index=True)
    number = Column(Integer, nullable=False)
    started_at = Column(DateTime, server_default=func.now(), nullable=False)
    deadline_at = Column(DateTime, nullable=True)
    submitted_at = Column(DateTime, nullable=True)
    layout = Column(Text, nullable=False)              # JSON: question order and option order shown
    answers = Column(Text, nullable=True)              # JSON: {question_id: [option indexes]}
    score = Column(Integer, nullable=True)             # marks
    total = Column(Integer, nullable=True)
    percent = Column(Integer, nullable=True)
    passed = Column(Boolean, nullable=True)
    late = Column(Boolean, nullable=False, default=False, server_default=false())


class TrainingCertificate(Base):
    __tablename__ = "training_certificates"

    id = Column(Integer, primary_key=True, index=True)
    certificate_id = Column(String(50), unique=True, index=True, nullable=False)
    number = Column(String(60), unique=True, index=True, nullable=False)
    verify_code = Column(String(40), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    enrolment_id = Column(String(50), ForeignKey(ENROLMENT_FK, ondelete="CASCADE"), nullable=False, index=True)
    course_id = Column(String(50), nullable=False, index=True)
    user_id = Column(String(50), ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False, index=True)
    credential_id = Column(String(50), nullable=True, index=True)
    staff_name = Column(String(200), nullable=False)
    staff_role = Column(String(40), nullable=True)
    course_title = Column(String(200), nullable=False)
    score = Column(Integer, nullable=True)
    issued_on = Column(String(10), nullable=False)
    expires_on = Column(String(10), nullable=True)
    status = Column(String(20), nullable=False, default="Active", server_default="Active")  # Active, Revoked
    issued_by_name = Column(String(200), nullable=True)
    approved_by_name = Column(String(200), nullable=True)
    revoked_reason = Column(Text, nullable=True)
    revoked_by_name = Column(String(200), nullable=True)
    revoked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
