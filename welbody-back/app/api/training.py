"""
Training courses.

The admin builds a course out of modules (each with its documents, videos, audio, pictures,
links and text, and an optional quiz), may add a final assessment, sets the progression and
completion rules, gives the course to everyone, to roles, to departments or to named people,
and follows progress: practical sign-off, approval, certificates (and revoking them).

Staff work through the modules in the order the rules allow (app/services/training_rules.py),
take the quizzes, and complete the course: that adds a Training record to their licences and
training and issues a numbered certificate with a QR code anyone can check at /verify/<code>.

Documents (PDF, PowerPoint) are stored in this database and served only to the hospital's
staff. Videos, audio and pictures go to Cloudinary (see app/services/cloudinary_service.py).
"""
import json
import random
import re
import secrets
import zipfile
from datetime import date, datetime, timedelta
from io import BytesIO
from typing import Literal, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_current_user, get_db, get_hospital_id, require_permission
from app.core.security import STAFF_ROLES, has_permissions
from app.db.tenant import system_access
from app.models.department import Department
from app.models.hospital import Hospital
from app.models.operations import StaffCredential
from app.models.training import (CATEGORIES, COURSE_TYPES, LEVELS, UNLOCK, TrainingAssessment, TrainingAttempt,
                                 TrainingCertificate, TrainingCourse, TrainingEnrolment, TrainingMaterial, TrainingModule,
                                 TrainingOpen, TrainingProgress, TrainingQuestion)
from app.models.user import User
from app.services import cloudinary_service as cloud
from app.services import training_rules as rules
from app.services.audit_service import AuditService
from app.services.notification_service import notify
from app.services.ops_common import display_name, me, new_id, today, utcnow

router = APIRouter(prefix="/training", tags=["Training"])

MANAGE = "training.manage"
TAKE = "training.take"

DOC_TYPES = {
    "pdf": ("application/pdf", "pdf"),
    "pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "ppt"),
    "ppt": ("application/vnd.ms-powerpoint", "ppt"),
}
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._ -]+")
LATE_GRACE = timedelta(seconds=60)      # a quiz sent this long after its time limit still counts
OPEN_STATES = ("Enrolled", "In progress")


# ------------------------------------------------------------------ helpers

def _ids(value: Optional[str]) -> list[str]:
    return rules.ids(value)


def _join(values: list[str]) -> str:
    return ",".join(sorted(set(v for v in values if v)))


def _course(db: Session, hospital_id: str, course_id: str) -> TrainingCourse:
    c = db.query(TrainingCourse).filter(TrainingCourse.course_id == course_id,
                                        TrainingCourse.hospital_id == hospital_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Course not found")
    return c


def _module(db: Session, hospital_id: str, module_id: str) -> TrainingModule:
    m = db.query(TrainingModule).filter(TrainingModule.module_id == module_id,
                                        TrainingModule.hospital_id == hospital_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Module not found")
    return m


def _modules(db: Session, course_id: str) -> list[TrainingModule]:
    return (db.query(TrainingModule).filter(TrainingModule.course_id == course_id)
            .order_by(TrainingModule.position, TrainingModule.id).all())


def _materials(db: Session, course_id: str) -> list[TrainingMaterial]:
    return (db.query(TrainingMaterial).filter(TrainingMaterial.course_id == course_id)
            .order_by(TrainingMaterial.position, TrainingMaterial.id).all())


def _material(db: Session, hospital_id: str, material_id: str) -> TrainingMaterial:
    m = db.query(TrainingMaterial).filter(TrainingMaterial.material_id == material_id,
                                          TrainingMaterial.hospital_id == hospital_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Material not found")
    return m


def _assessment(db: Session, hospital_id: str, assessment_id: str) -> TrainingAssessment:
    a = db.query(TrainingAssessment).filter(TrainingAssessment.assessment_id == assessment_id,
                                            TrainingAssessment.hospital_id == hospital_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return a


def _material_out(m: TrainingMaterial) -> dict:
    out = {"material_id": m.material_id, "module_id": m.module_id, "kind": m.kind, "title": m.title,
           "description": m.description, "body": m.body, "position": m.position, "mandatory": m.mandatory,
           "allow_download": m.allow_download, "est_minutes": m.est_minutes, "filename": m.filename, "size": m.size,
           "content_type": m.content_type, "duration_seconds": m.duration_seconds,
           "url": None, "url_low": None, "poster": None}
    if m.kind in ("video", "audio", "image") and m.public_id:
        out.update(cloud.delivery_urls(m.kind, m.public_id, m.version, m.file_format))
    elif m.kind == "link":
        out["url"] = m.url
    return out


def _module_out(m: TrainingModule) -> dict:
    return {"module_id": m.module_id, "title": m.title, "description": m.description, "objectives": m.objectives,
            "est_minutes": m.est_minutes, "mandatory": m.mandatory, "unlock": m.unlock, "opens_on": m.opens_on,
            "status": m.status, "position": m.position}


def _assessment_out(a: TrainingAssessment, questions: int) -> dict:
    return {"assessment_id": a.assessment_id, "module_id": a.module_id, "title": a.title,
            "instructions": a.instructions, "pass_mark": a.pass_mark, "max_attempts": a.max_attempts,
            "time_limit_minutes": a.time_limit_minutes, "shuffle_questions": a.shuffle_questions,
            "shuffle_options": a.shuffle_options, "show_answers": a.show_answers, "mandatory": a.mandatory,
            "questions": questions}


def _cover(c: TrainingCourse) -> Optional[str]:
    if not c.cover_public_id:
        return None
    return cloud.delivery_urls("image", c.cover_public_id, c.cover_version, None).get("poster")


def _course_out(c: TrainingCourse, materials: Optional[int] = None) -> dict:
    return {
        "course_id": c.course_id, "title": c.title, "code": c.code, "category": c.category, "level": c.level,
        "course_type": c.course_type, "description": c.description, "objectives": c.objectives,
        "outcomes": c.outcomes, "tags": _ids(c.tags), "duration_hours": c.duration_hours,
        "all_staff": c.all_staff, "audience": _ids(c.audience), "departments": _ids(c.departments),
        "mandatory": c.mandatory, "starts_on": c.starts_on, "ends_on": c.ends_on, "due_days": c.due_days,
        "enrol_by": c.enrol_by, "grace_days": c.grace_days, "prerequisites": _ids(c.prerequisites),
        "strict_order": c.strict_order, "completion_percent": c.completion_percent,
        "require_all_modules": c.require_all_modules, "require_assessments": c.require_assessments,
        "require_practical": c.require_practical, "practical_notes": c.practical_notes,
        "require_approval": c.require_approval, "certificate": c.certificate, "validity_months": c.validity_months,
        "signatory_name": c.signatory_name, "signatory_title": c.signatory_title,
        "status": c.status, "cover": _cover(c), "created_by": c.created_by_name, "updated_by": c.updated_by_name,
        "published_by": c.published_by_name, "published_at": c.published_at, "created_at": c.created_at,
        "updated_at": c.updated_at, "materials": materials,
    }


def add_months(d: date, months: int) -> date:
    """The same day `months` later (the month's last day when it has fewer days)."""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    return date(year, month, min(d.day, (nxt - timedelta(days=1)).day))


def _due(course: TrainingCourse) -> Optional[str]:
    """The earlier of "days to finish" from today and the course's own end date."""
    options = [course.ends_on] if course.ends_on else []
    if course.due_days:
        options.append((date.fromisoformat(today()) + timedelta(days=course.due_days)).isoformat())
    return min(options) if options else None


def _overdue(e: TrainingEnrolment, course: Optional[TrainingCourse]) -> bool:
    if e.status not in OPEN_STATES or not e.due_on:
        return False
    grace = course.grace_days if course else 0
    return (date.fromisoformat(e.due_on) + timedelta(days=grace or 0)).isoformat() < today()


def _state(e: TrainingEnrolment, course: Optional[TrainingCourse]) -> str:
    if _overdue(e, course):
        return "Overdue"
    return {"Enrolled": "Not started"}.get(e.status, e.status)


def _enrol(db: Session, course: TrainingCourse, people: list[User], by_name: Optional[str], manual: bool = False) -> int:
    """Give the course to these people (once each) and tell them. Not committed."""
    if not manual and course.enrol_by and today() > course.enrol_by:
        return 0
    have = {u for (u,) in db.query(TrainingEnrolment.user_id).filter(TrainingEnrolment.course_id == course.course_id)}
    new = [p for p in people if p.user_id not in have and p.role != "ADMIN"]
    due = _due(course)
    for p in new:
        db.add(TrainingEnrolment(enrolment_id=new_id("ENR"), hospital_id=course.hospital_id, course_id=course.course_id,
                                 user_id=p.user_id, staff_name=display_name(p), staff_role=p.role,
                                 department_id=p.department_id, enrol_type="Manual" if manual else "Automatic",
                                 assigned_by_name=by_name, due_on=due, status="Enrolled"))
    notify(db, course.hospital_id, [p.user_id for p in new], "training",
           f"{'Required training' if course.mandatory else 'New training'}: {course.title}",
           f"Finish by {due}" if due else None, f"/training/{course.course_id}")
    return len(new)


def _in_audience(course: TrainingCourse, user: User) -> bool:
    if user.role == "ADMIN" or not user.is_active:
        return False
    return (course.all_staff or user.role in _ids(course.audience)
            or (user.department_id is not None and user.department_id in _ids(course.departments)))


def _audience_staff(db: Session, course: TrainingCourse) -> list[User]:
    if not (course.all_staff or course.audience or course.departments):
        return []
    people = db.query(User).filter(User.hospital_id == course.hospital_id, User.is_active.is_(True)).all()
    return [u for u in people if _in_audience(course, u)]


def _enrolment(db: Session, hospital_id: str, enrolment_id: str) -> TrainingEnrolment:
    e = db.query(TrainingEnrolment).filter(TrainingEnrolment.enrolment_id == enrolment_id,
                                           TrainingEnrolment.hospital_id == hospital_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Training not found")
    return e


def _own_enrolment(db: Session, hospital_id: str, enrolment_id: str, current_user: dict) -> TrainingEnrolment:
    e = _enrolment(db, hospital_id, enrolment_id)
    if e.user_id != current_user["user_id"]:
        raise HTTPException(status_code=404, detail="Training not found")
    return e


def _counts(db: Session, course_id: str) -> tuple[set[str], dict[str, int]]:
    """Required parts of the course's published modules, and how many each enrolment has done."""
    published = {m.module_id for m in _modules(db, course_id) if m.status == "Published"}
    mats = [m for m in _materials(db, course_id) if m.module_id in published]
    counted = {m.material_id for m in mats if m.mandatory} or {m.material_id for m in mats}
    done: dict[str, int] = {}
    if counted:
        for (eid,) in db.query(TrainingProgress.enrolment_id).filter(TrainingProgress.material_id.in_(counted)):
            done[eid] = done.get(eid, 0) + 1
    return counted, done


def _enrolment_out(e: TrainingEnrolment, course: Optional[TrainingCourse], total: int = 0, done: int = 0) -> dict:
    return {"enrolment_id": e.enrolment_id, "course_id": e.course_id, "user_id": e.user_id, "staff_name": e.staff_name,
            "staff_role": e.staff_role, "enrol_type": e.enrol_type, "assigned_by": e.assigned_by_name,
            "status": e.status, "state": _state(e, course), "due_on": e.due_on, "started_at": e.started_at,
            "submitted_at": e.submitted_at, "completed_at": e.completed_at, "withdrawn_at": e.withdrawn_at,
            "practical_signed_by": e.practical_signed_by_name, "practical_signed_at": e.practical_signed_at,
            "practical_result": e.practical_result, "approved_by": e.approved_by_name, "approved_at": e.approved_at,
            "final_score": e.final_score, "notes": e.notes, "credential_id": e.credential_id,
            "materials_done": done, "materials_total": total,
            "percent": 100 if e.status == "Completed" else (round(100 * done / total) if total else 0)}


def _verify_url(code: str) -> str:
    return f"{settings.PUBLIC_APP_URL}/verify/{code}"


def _certificate_out(c: TrainingCertificate) -> dict:
    expired = c.status == "Active" and c.expires_on and c.expires_on < today()
    return {"certificate_id": c.certificate_id, "number": c.number, "staff_name": c.staff_name,
            "staff_role": c.staff_role, "course_id": c.course_id, "course_title": c.course_title, "score": c.score,
            "issued_on": c.issued_on, "expires_on": c.expires_on, "status": "Expired" if expired else c.status,
            "credential_id": c.credential_id, "enrolment_id": c.enrolment_id, "verify_url": _verify_url(c.verify_code),
            "issued_by": c.issued_by_name, "approved_by": c.approved_by_name, "revoked_reason": c.revoked_reason,
            "revoked_by": c.revoked_by_name, "revoked_at": c.revoked_at}


def certificate_for_pdf(db: Session, credential_id: str) -> Optional[dict]:
    """What the certificate PDF prints for a Training record that came from a course (or None)."""
    c = db.query(TrainingCertificate).filter(TrainingCertificate.credential_id == credential_id).first()
    if not c:
        return None
    course = db.query(TrainingCourse).filter(TrainingCourse.course_id == c.course_id).first()
    return {**_certificate_out(c), "status": c.status,
            "signatory_name": course.signatory_name if course else None,
            "signatory_title": course.signatory_title if course else None}


def _either(current_user: dict = Depends(get_current_user)) -> dict:
    """Staff who take training, or the admin who manages it."""
    role = current_user.get("role")
    if not (has_permissions(role, TAKE) or has_permissions(role, MANAGE)):
        raise HTTPException(status_code=403, detail="You do not have permission to perform this action")
    return current_user


def _admins(db: Session, hospital_id: str) -> list[str]:
    return [u for (u,) in db.query(User.user_id).filter(User.hospital_id == hospital_id, User.role == "ADMIN",
                                                         User.is_active.is_(True))]


# ------------------------------------------------------------------ media (Cloudinary)

@router.get("/media/config")
def media_config(current_user: dict = Depends(require_permission(MANAGE))):
    return {"cloudinary": cloud.enabled(), "max_file_mb": settings.TRAINING_FILE_MAX_MB,
            "video_formats": cloud.FORMATS["video"], "audio_formats": cloud.FORMATS["audio"],
            "image_formats": cloud.FORMATS["image"]}


class SignatureIn(BaseModel):
    kind: Literal["video", "audio", "image"]


@router.post("/media/signature")
def media_signature(payload: SignatureIn, current_user: dict = Depends(require_permission(MANAGE)),
                    hospital_id: str = Depends(get_hospital_id)):
    if not cloud.enabled():
        raise HTTPException(status_code=503, detail="Video, audio and picture uploads are not set up. Add "
                                                    "CLOUDINARY_URL on the server, or add the video as a link.")
    return cloud.sign_upload(hospital_id, payload.kind)


class UploadedMedia(BaseModel):
    public_id: str = Field(min_length=3, max_length=300)
    version: str = Field(min_length=1, max_length=30)
    signature: str = Field(min_length=10, max_length=100)
    format: Optional[str] = Field(None, max_length=20)
    duration: Optional[float] = None


def _checked(hospital_id: str, media: UploadedMedia) -> None:
    if not cloud.verify_upload(hospital_id, media.public_id, media.version, media.signature):
        raise HTTPException(status_code=400, detail="This upload could not be confirmed with Cloudinary. Upload it again.")


# ------------------------------------------------------------------ courses (admin)

class CourseIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    code: Optional[str] = Field(None, max_length=30)
    category: Optional[str] = Field(None, max_length=60)
    level: Optional[str] = None
    course_type: Optional[str] = None
    description: Optional[str] = Field(None, max_length=5000)
    objectives: Optional[str] = Field(None, max_length=5000)
    outcomes: Optional[str] = Field(None, max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    duration_hours: Optional[int] = Field(None, ge=1, le=1000)
    all_staff: bool = False
    audience: list[str] = Field(default_factory=list)
    departments: list[str] = Field(default_factory=list, max_length=50)
    mandatory: bool = False
    starts_on: Optional[date] = None
    ends_on: Optional[date] = None
    due_days: Optional[int] = Field(None, ge=1, le=365)
    enrol_by: Optional[date] = None
    grace_days: int = Field(0, ge=0, le=90)
    prerequisites: list[str] = Field(default_factory=list, max_length=20)
    strict_order: bool = True
    completion_percent: int = Field(100, ge=1, le=100)
    require_all_modules: bool = True
    require_assessments: bool = True
    require_practical: bool = False
    practical_notes: Optional[str] = Field(None, max_length=3000)
    require_approval: bool = False
    certificate: bool = True
    validity_months: Optional[int] = Field(None, ge=1, le=120)
    signatory_name: Optional[str] = Field(None, max_length=200)
    signatory_title: Optional[str] = Field(None, max_length=200)


def _text(v: Optional[str]) -> Optional[str]:
    return (v or "").strip() or None


def _course_fields(db: Session, hospital_id: str, payload: CourseIn, course_id: Optional[str] = None) -> dict:
    roles = sorted(set(payload.audience))
    bad = [r for r in roles if r not in STAFF_ROLES]
    if bad:
        raise HTTPException(status_code=422, detail=f"Audience: unknown role {', '.join(bad)}")
    for name, value, allowed in (("Category", payload.category, CATEGORIES), ("Level", payload.level, LEVELS),
                                 ("Course type", payload.course_type, COURSE_TYPES)):
        if value and value not in allowed:
            raise HTTPException(status_code=422, detail=f"{name}: choose one of the list")
    if payload.departments:
        known = {d for (d,) in db.query(Department.department_id).filter(Department.hospital_id == hospital_id,
                                                                          Department.department_id.in_(payload.departments))}
        if known != set(payload.departments):
            raise HTTPException(status_code=422, detail="Departments: one of them is not in this hospital")
    prereq = sorted(set(payload.prerequisites) - {course_id})
    if prereq:
        known = {c for (c,) in db.query(TrainingCourse.course_id).filter(TrainingCourse.hospital_id == hospital_id,
                                                                          TrainingCourse.course_id.in_(prereq))}
        if known != set(prereq):
            raise HTTPException(status_code=422, detail="Prerequisites: one of the courses is not in this hospital")
    if payload.starts_on and payload.ends_on and payload.ends_on < payload.starts_on:
        raise HTTPException(status_code=422, detail="End date: it is before the start date")
    if payload.enrol_by and payload.ends_on and payload.enrol_by > payload.ends_on:
        raise HTTPException(status_code=422, detail="Enrol by: it is after the course ends")
    iso = lambda d: d.isoformat() if d else None  # noqa: E731
    return {"title": payload.title.strip(), "code": _text(payload.code), "category": payload.category or None,
            "level": payload.level or None, "course_type": payload.course_type or None,
            "description": _text(payload.description), "objectives": _text(payload.objectives),
            "outcomes": _text(payload.outcomes), "tags": _join([t.strip()[:30] for t in payload.tags]) or None,
            "duration_hours": payload.duration_hours, "all_staff": payload.all_staff, "audience": ",".join(roles),
            "departments": _join(payload.departments), "mandatory": payload.mandatory,
            "starts_on": iso(payload.starts_on), "ends_on": iso(payload.ends_on), "due_days": payload.due_days,
            "enrol_by": iso(payload.enrol_by), "grace_days": payload.grace_days, "prerequisites": _join(prereq),
            "strict_order": payload.strict_order, "completion_percent": payload.completion_percent,
            "require_all_modules": payload.require_all_modules, "require_assessments": payload.require_assessments,
            "require_practical": payload.require_practical, "practical_notes": _text(payload.practical_notes),
            "require_approval": payload.require_approval, "certificate": payload.certificate,
            "validity_months": payload.validity_months, "signatory_name": _text(payload.signatory_name),
            "signatory_title": _text(payload.signatory_title)}


@router.get("/options")
def training_options(db: Session = Depends(get_db), current_user: dict = Depends(require_permission(MANAGE)),
                     hospital_id: str = Depends(get_hospital_id)):
    """The lists the course form chooses from."""
    departments = (db.query(Department).filter(Department.hospital_id == hospital_id, Department.is_active.is_(True))
                   .order_by(Department.name).all())
    courses = (db.query(TrainingCourse).filter(TrainingCourse.hospital_id == hospital_id,
                                               TrainingCourse.status != "Archived").order_by(TrainingCourse.title).all())
    return {"categories": CATEGORIES, "levels": LEVELS, "course_types": COURSE_TYPES, "unlock": UNLOCK,
            "roles": sorted(r for r in STAFF_ROLES if r != "ADMIN"),
            "departments": [{"department_id": d.department_id, "name": d.name} for d in departments],
            "courses": [{"course_id": c.course_id, "title": c.title} for c in courses]}


@router.get("/courses")
def list_courses(db: Session = Depends(get_db), current_user: dict = Depends(require_permission(MANAGE)),
                 hospital_id: str = Depends(get_hospital_id)):
    courses = (db.query(TrainingCourse).filter(TrainingCourse.hospital_id == hospital_id)
               .order_by(TrainingCourse.created_at.desc(), TrainingCourse.id.desc()).all())
    counts = dict(db.query(TrainingMaterial.course_id, func.count(TrainingMaterial.id))
                  .filter(TrainingMaterial.hospital_id == hospital_id).group_by(TrainingMaterial.course_id).all())
    modules = dict(db.query(TrainingModule.course_id, func.count(TrainingModule.id))
                   .filter(TrainingModule.hospital_id == hospital_id).group_by(TrainingModule.course_id).all())
    enrolments = db.query(TrainingEnrolment).filter(TrainingEnrolment.hospital_id == hospital_id).all()
    by_id = {c.course_id: c for c in courses}
    out = []
    for c in courses:
        mine = [e for e in enrolments if e.course_id == c.course_id and e.status != "Withdrawn"]
        out.append({**_course_out(c, counts.get(c.course_id, 0)), "modules": modules.get(c.course_id, 0),
                    "enrolled": len(mine), "completed": sum(1 for e in mine if e.status == "Completed"),
                    "awaiting": sum(1 for e in mine if e.status == "Awaiting approval"),
                    "overdue": sum(1 for e in mine if _overdue(e, by_id.get(e.course_id)))})
    return {"courses": out, "cloudinary": cloud.enabled()}


@router.post("/courses", status_code=status.HTTP_201_CREATED)
def create_course(payload: CourseIn, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE)),
                  hospital_id: str = Depends(get_hospital_id)):
    by = display_name(me(db, current_user))
    c = TrainingCourse(course_id=new_id("CRS"), hospital_id=hospital_id, status="Draft", created_by_name=by,
                       updated_by_name=by, **_course_fields(db, hospital_id, payload))
    db.add(c)
    db.add(TrainingModule(module_id=new_id("MOD"), hospital_id=hospital_id, course_id=c.course_id, position=1,
                          title="Module 1", unlock="immediate", created_by_name=by))
    db.commit()
    AuditService.log_for_user(db, current_user, "TRAINING_COURSE_CREATED", "/training/courses", "POST", c.course_id)
    return _course_out(c, 0)


@router.get("/courses/{course_id}")
def course_detail(course_id: str, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE)),
                  hospital_id: str = Depends(get_hospital_id)):
    c = _course(db, hospital_id, course_id)
    modules = _modules(db, course_id)
    materials = _materials(db, course_id)
    assessments = db.query(TrainingAssessment).filter(TrainingAssessment.course_id == course_id).order_by(
        TrainingAssessment.id).all()
    qcount = dict(db.query(TrainingQuestion.assessment_id, func.count(TrainingQuestion.id)).filter(
        TrainingQuestion.assessment_id.in_([a.assessment_id for a in assessments] or [""])).group_by(
        TrainingQuestion.assessment_id).all())
    enrolments = (db.query(TrainingEnrolment).filter(TrainingEnrolment.course_id == course_id)
                  .order_by(TrainingEnrolment.staff_name).all())
    counted, done = _counts(db, course_id)
    certs = {x.enrolment_id: x for x in db.query(TrainingCertificate).filter(TrainingCertificate.course_id == course_id)}
    prereq = _ids(c.prerequisites)
    titles = dict(db.query(TrainingCourse.course_id, TrainingCourse.title).filter(
        TrainingCourse.course_id.in_(prereq or [""])).all())
    return {
        **_course_out(c, len(materials)),
        "prerequisite_titles": [titles.get(p, p) for p in prereq],
        "modules": [{**_module_out(m),
                     "materials": [_material_out(x) for x in materials if x.module_id == m.module_id],
                     "assessments": [_assessment_out(a, qcount.get(a.assessment_id, 0)) for a in assessments
                                     if a.module_id == m.module_id]} for m in modules],
        "final_assessments": [_assessment_out(a, qcount.get(a.assessment_id, 0)) for a in assessments if not a.module_id],
        "enrolments": [{**_enrolment_out(e, c, len(counted), done.get(e.enrolment_id, 0)),
                        "certificate": _certificate_out(certs[e.enrolment_id]) if e.enrolment_id in certs else None}
                       for e in enrolments],
        "cloudinary": cloud.enabled(),
    }


@router.put("/courses/{course_id}")
def update_course(course_id: str, payload: CourseIn, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE)),
                  hospital_id: str = Depends(get_hospital_id)):
    c = _course(db, hospital_id, course_id)
    for k, v in _course_fields(db, hospital_id, payload, course_id).items():
        setattr(c, k, v)
    by = display_name(me(db, current_user))
    c.updated_by_name = by
    added = _enrol(db, c, _audience_staff(db, c), by) if c.status == "Published" else 0
    db.commit()
    return {**_course_out(c, len(_materials(db, course_id))), "newly_enrolled": added}


def _publish_problems(db: Session, c: TrainingCourse) -> list[str]:
    problems = []
    published = [m for m in _modules(db, c.course_id) if m.status == "Published"]
    materials = _materials(db, c.course_id)
    if not any(x.module_id in {m.module_id for m in published} for x in materials):
        problems.append("Add at least one document, video or link to a published module.")
    for a in db.query(TrainingAssessment).filter(TrainingAssessment.course_id == c.course_id):
        if a.mandatory and not db.query(TrainingQuestion.id).filter(
                TrainingQuestion.assessment_id == a.assessment_id).first():
            problems.append(f'"{a.title}" has no questions: add some or make it optional.')
    return problems


@router.post("/courses/{course_id}/publish")
def publish_course(course_id: str, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission(MANAGE)),
                   hospital_id: str = Depends(get_hospital_id)):
    """Make the course available and give it to everyone in its audience."""
    c = _course(db, hospital_id, course_id)
    problems = _publish_problems(db, c)
    if problems:
        raise HTTPException(status_code=422, detail=" ".join(problems))
    by = display_name(me(db, current_user))
    c.status = "Published"
    c.published_at = c.published_at or utcnow()
    c.published_by_name = by
    added = _enrol(db, c, _audience_staff(db, c), by)
    db.commit()
    AuditService.log_for_user(db, current_user, "TRAINING_COURSE_PUBLISHED", "/training/courses", "POST",
                              f"{c.course_id}: {added} enrolled")
    return {**_course_out(c), "newly_enrolled": added}


@router.post("/courses/{course_id}/unpublish")
def unpublish_course(course_id: str, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_permission(MANAGE)),
                     hospital_id: str = Depends(get_hospital_id)):
    """Hide the course for now (for corrections); progress is kept and comes back on publishing."""
    c = _course(db, hospital_id, course_id)
    c.status = "Unpublished"
    db.commit()
    return _course_out(c)


@router.post("/courses/{course_id}/archive")
def archive_course(course_id: str, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission(MANAGE)),
                   hospital_id: str = Depends(get_hospital_id)):
    """Retire the course; finished records and certificates stay."""
    c = _course(db, hospital_id, course_id)
    c.status = "Archived"
    db.commit()
    return _course_out(c)


class AssignIn(BaseModel):
    user_ids: list[str] = Field(min_length=1, max_length=500)


@router.post("/courses/{course_id}/assign")
def assign_course(course_id: str, payload: AssignIn, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE)),
                  hospital_id: str = Depends(get_hospital_id)):
    """Give the course to named people (in addition to its audience)."""
    c = _course(db, hospital_id, course_id)
    if c.status != "Published":
        raise HTTPException(status_code=422, detail="Publish the course before giving it to people.")
    if c.enrol_by and today() > c.enrol_by:
        raise HTTPException(status_code=422, detail=f"Enrolment closed on {c.enrol_by}. Change the date to add people.")
    people = db.query(User).filter(User.hospital_id == hospital_id, User.is_active.is_(True),
                                   User.user_id.in_(payload.user_ids)).all()
    if len(people) != len(set(payload.user_ids)):
        raise HTTPException(status_code=404, detail="Staff member not found")
    added = _enrol(db, c, people, display_name(me(db, current_user)), manual=True)
    db.commit()
    return {"newly_enrolled": added}


def _delete_enrolment_rows(db: Session, enrolment_ids: list[str]) -> None:
    if not enrolment_ids:
        return
    for model in (TrainingProgress, TrainingOpen, TrainingAttempt):
        db.query(model).filter(model.enrolment_id.in_(enrolment_ids)).delete(synchronize_session=False)


@router.delete("/enrolments/{enrolment_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_enrolment(enrolment_id: str, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_permission(MANAGE)),
                     hospital_id: str = Depends(get_hospital_id)):
    """Take the course away entirely (given by mistake). Once started, withdraw instead."""
    e = _enrolment(db, hospital_id, enrolment_id)
    if e.status == "Completed":
        raise HTTPException(status_code=409, detail="This person has finished the course; the record stays.")
    _delete_enrolment_rows(db, [e.enrolment_id])
    db.delete(e)
    db.commit()


@router.delete("/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(course_id: str, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE)),
                  hospital_id: str = Depends(get_hospital_id)):
    c = _course(db, hospital_id, course_id)
    if db.query(TrainingEnrolment).filter(TrainingEnrolment.course_id == course_id,
                                          TrainingEnrolment.status == "Completed").first():
        raise HTTPException(status_code=409, detail="Staff have finished this course. Archive it instead, so their "
                                                    "records and certificates stay.")
    media = [(m.kind, m.public_id) for m in _materials(db, course_id) if m.public_id]
    if c.cover_public_id:
        media.append(("image", c.cover_public_id))
    enrolment_ids = [e for (e,) in db.query(TrainingEnrolment.enrolment_id).filter(TrainingEnrolment.course_id == course_id)]
    _delete_enrolment_rows(db, enrolment_ids)
    db.query(TrainingCertificate).filter(TrainingCertificate.course_id == course_id).delete(synchronize_session=False)
    db.query(TrainingEnrolment).filter(TrainingEnrolment.course_id == course_id).delete(synchronize_session=False)
    aids = [a for (a,) in db.query(TrainingAssessment.assessment_id).filter(TrainingAssessment.course_id == course_id)]
    if aids:
        db.query(TrainingQuestion).filter(TrainingQuestion.assessment_id.in_(aids)).delete(synchronize_session=False)
    db.query(TrainingAssessment).filter(TrainingAssessment.course_id == course_id).delete(synchronize_session=False)
    db.query(TrainingMaterial).filter(TrainingMaterial.course_id == course_id).delete(synchronize_session=False)
    db.query(TrainingModule).filter(TrainingModule.course_id == course_id).delete(synchronize_session=False)
    db.delete(c)
    db.commit()
    for kind, public_id in media:
        cloud.delete(kind, public_id)
    AuditService.log_for_user(db, current_user, "TRAINING_COURSE_DELETED", "/training/courses", "DELETE", course_id)


@router.put("/courses/{course_id}/cover")
def set_cover(course_id: str, payload: UploadedMedia, db: Session = Depends(get_db),
              current_user: dict = Depends(require_permission(MANAGE)),
              hospital_id: str = Depends(get_hospital_id)):
    c = _course(db, hospital_id, course_id)
    _checked(hospital_id, payload)
    old = c.cover_public_id
    c.cover_public_id, c.cover_version = payload.public_id, payload.version
    db.commit()
    if old and old != payload.public_id:
        cloud.delete("image", old)
    return _course_out(c)


# ------------------------------------------------------------------ modules (admin)

class ModuleIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: Optional[str] = Field(None, max_length=3000)
    objectives: Optional[str] = Field(None, max_length=3000)
    est_minutes: Optional[int] = Field(None, ge=1, le=10000)
    mandatory: bool = True
    unlock: Literal["immediate", "after_previous", "scheduled"] = "after_previous"
    opens_on: Optional[date] = None
    status: Literal["Draft", "Published"] = "Published"


def _module_fields(payload: ModuleIn) -> dict:
    if payload.unlock == "scheduled" and not payload.opens_on:
        raise HTTPException(status_code=422, detail="Opens on: give the date for a scheduled module")
    return {"title": payload.title.strip(), "description": _text(payload.description),
            "objectives": _text(payload.objectives), "est_minutes": payload.est_minutes, "mandatory": payload.mandatory,
            "unlock": payload.unlock, "opens_on": payload.opens_on.isoformat() if payload.opens_on else None,
            "status": payload.status}


@router.post("/courses/{course_id}/modules", status_code=status.HTTP_201_CREATED)
def add_module(course_id: str, payload: ModuleIn, db: Session = Depends(get_db),
               current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    _course(db, hospital_id, course_id)
    top = db.query(func.max(TrainingModule.position)).filter(TrainingModule.course_id == course_id).scalar() or 0
    m = TrainingModule(module_id=new_id("MOD"), hospital_id=hospital_id, course_id=course_id, position=top + 1,
                       created_by_name=display_name(me(db, current_user)), **_module_fields(payload))
    db.add(m)
    db.commit()
    return _module_out(m)


@router.put("/modules/{module_id}")
def update_module(module_id: str, payload: ModuleIn, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    m = _module(db, hospital_id, module_id)
    for k, v in _module_fields(payload).items():
        setattr(m, k, v)
    db.commit()
    return _module_out(m)


@router.delete("/modules/{module_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_module(module_id: str, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    """The module with its parts and quiz."""
    m = _module(db, hospital_id, module_id)
    if db.query(TrainingModule).filter(TrainingModule.course_id == m.course_id).count() <= 1:
        raise HTTPException(status_code=409, detail="A course needs at least one module.")
    mats = db.query(TrainingMaterial).filter(TrainingMaterial.module_id == module_id).all()
    media = [(x.kind, x.public_id) for x in mats if x.public_id]
    mids = [x.material_id for x in mats]
    if mids:
        for model in (TrainingProgress, TrainingOpen):
            db.query(model).filter(model.material_id.in_(mids)).delete(synchronize_session=False)
        db.query(TrainingMaterial).filter(TrainingMaterial.material_id.in_(mids)).delete(synchronize_session=False)
    for a in db.query(TrainingAssessment).filter(TrainingAssessment.module_id == module_id).all():
        _drop_assessment(db, a)
    db.delete(m)
    db.commit()
    for kind, public_id in media:
        cloud.delete(kind, public_id)


class ModuleOrderIn(BaseModel):
    module_ids: list[str] = Field(min_length=1, max_length=100)


@router.put("/courses/{course_id}/modules/order")
def reorder_modules(course_id: str, payload: ModuleOrderIn, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    _course(db, hospital_id, course_id)
    modules = {m.module_id: m for m in _modules(db, course_id)}
    if set(payload.module_ids) != set(modules) or len(payload.module_ids) != len(modules):
        raise HTTPException(status_code=422, detail="Send every module of the course once.")
    for i, mid in enumerate(payload.module_ids, start=1):
        modules[mid].position = i
    db.commit()
    return {"modules": [_module_out(m) for m in _modules(db, course_id)]}


# ------------------------------------------------------------------ materials (admin)

def _target_module(db: Session, hospital_id: str, course_id: str, module_id: Optional[str]) -> str:
    if module_id:
        m = _module(db, hospital_id, module_id)
        if m.course_id != course_id:
            raise HTTPException(status_code=404, detail="Module not found")
        return m.module_id
    first = _modules(db, course_id)
    if first:
        return first[0].module_id
    m = TrainingModule(module_id=new_id("MOD"), hospital_id=hospital_id, course_id=course_id, position=1,
                       title="Module 1", unlock="immediate")
    db.add(m)
    db.flush()
    return m.module_id


def _next_position(db: Session, module_id: str) -> int:
    top = db.query(func.max(TrainingMaterial.position)).filter(TrainingMaterial.module_id == module_id).scalar()
    return (top or 0) + 1


def _document_kind(data: bytes) -> str:
    """The real type of an uploaded document (not what the browser claims), or 400."""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(_OLE):
        return "ppt"
    if data.startswith(b"PK"):
        try:
            with zipfile.ZipFile(BytesIO(data)) as z:
                if "ppt/presentation.xml" in z.namelist():
                    return "pptx"
        except zipfile.BadZipFile:
            pass
    raise HTTPException(status_code=400, detail="Upload a PDF or a PowerPoint file (.ppt or .pptx).")


class PartFlags(BaseModel):
    mandatory: bool = True
    allow_download: bool = True
    est_minutes: Optional[int] = Field(None, ge=1, le=1000)
    module_id: Optional[str] = None


def _new_material(db: Session, hospital_id: str, course_id: str, module_id: str, current_user: dict,
                  **fields) -> TrainingMaterial:
    m = TrainingMaterial(material_id=new_id("MAT"), hospital_id=hospital_id, course_id=course_id, module_id=module_id,
                         position=_next_position(db, module_id), created_by_name=display_name(me(db, current_user)),
                         **fields)
    db.add(m)
    db.commit()
    return m


@router.post("/courses/{course_id}/materials/file", status_code=status.HTTP_201_CREATED)
async def add_document(course_id: str, request: Request, title: str = Query(..., min_length=2, max_length=200),
                       filename: str = Query("document", max_length=200),
                       description: Optional[str] = Query(None, max_length=2000),
                       module_id: Optional[str] = Query(None, max_length=50),
                       mandatory: bool = Query(True), allow_download: bool = Query(True),
                       est_minutes: Optional[int] = Query(None, ge=1, le=1000),
                       db: Session = Depends(get_db), current_user: dict = Depends(require_permission(MANAGE)),
                       hospital_id: str = Depends(get_hospital_id)):
    """A PDF or PowerPoint file as the request body; its details are query parameters."""
    _course(db, hospital_id, course_id)
    limit = settings.TRAINING_FILE_MAX_MB * 1024 * 1024
    too_big = HTTPException(status_code=413, detail=f"The file is larger than {settings.TRAINING_FILE_MAX_MB} MB.")
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise too_big
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise too_big
    data = bytes(body)
    if not data:
        raise HTTPException(status_code=400, detail="The file is empty.")
    ext = _document_kind(data)
    mime, kind = DOC_TYPES[ext]
    name = re.split(r"[\\/]", filename)[-1]
    base = _SAFE_NAME.sub("_", name.rsplit(".", 1)[0]).strip(". ")[:80] or "document"
    target = _target_module(db, hospital_id, course_id, module_id)
    m = _new_material(db, hospital_id, course_id, target, current_user, kind=kind, title=title.strip(),
                      description=_text(description), filename=f"{base}.{ext}", content_type=mime, size=len(data),
                      content=data, mandatory=mandatory, allow_download=allow_download, est_minutes=est_minutes)
    return _material_out(m)


class MediaMaterialIn(UploadedMedia, PartFlags):
    kind: Literal["video", "audio", "image"]
    title: str = Field(min_length=2, max_length=200)
    description: Optional[str] = Field(None, max_length=2000)


@router.post("/courses/{course_id}/materials/media", status_code=status.HTTP_201_CREATED)
def add_media(course_id: str, payload: MediaMaterialIn, db: Session = Depends(get_db),
              current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    """A video, recording or picture the browser has just uploaded to Cloudinary."""
    _course(db, hospital_id, course_id)
    _checked(hospital_id, payload)
    target = _target_module(db, hospital_id, course_id, payload.module_id)
    m = _new_material(db, hospital_id, course_id, target, current_user, kind=payload.kind, title=payload.title.strip(),
                      description=_text(payload.description), public_id=payload.public_id, version=payload.version,
                      file_format=(payload.format or "")[:20] or None,
                      duration_seconds=round(payload.duration) if payload.duration else None,
                      mandatory=payload.mandatory, allow_download=payload.allow_download,
                      est_minutes=payload.est_minutes)
    return _material_out(m)


class LinkIn(PartFlags):
    title: str = Field(min_length=2, max_length=200)
    url: str = Field(min_length=8, max_length=1000)
    description: Optional[str] = Field(None, max_length=2000)


@router.post("/courses/{course_id}/materials/link", status_code=status.HTTP_201_CREATED)
def add_link(course_id: str, payload: LinkIn, db: Session = Depends(get_db),
             current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    """A link (for example a video on YouTube or a WHO course page). Secure links (https) only."""
    _course(db, hospital_id, course_id)
    parsed = urlparse(payload.url.strip())
    if parsed.scheme != "https" or not parsed.netloc:
        raise HTTPException(status_code=422, detail="Link: give a full secure address starting with https://")
    target = _target_module(db, hospital_id, course_id, payload.module_id)
    m = _new_material(db, hospital_id, course_id, target, current_user, kind="link", title=payload.title.strip(),
                      description=_text(payload.description), url=payload.url.strip(), mandatory=payload.mandatory,
                      allow_download=payload.allow_download, est_minutes=payload.est_minutes)
    return _material_out(m)


class TextIn(PartFlags):
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=1, max_length=50000)
    description: Optional[str] = Field(None, max_length=2000)


@router.post("/courses/{course_id}/materials/text", status_code=status.HTTP_201_CREATED)
def add_text(course_id: str, payload: TextIn, db: Session = Depends(get_db),
             current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    """A reading written straight into the course."""
    _course(db, hospital_id, course_id)
    target = _target_module(db, hospital_id, course_id, payload.module_id)
    m = _new_material(db, hospital_id, course_id, target, current_user, kind="text", title=payload.title.strip(),
                      description=_text(payload.description), body=payload.body.strip(), mandatory=payload.mandatory,
                      allow_download=payload.allow_download, est_minutes=payload.est_minutes)
    return _material_out(m)


class MaterialUpdate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: Optional[str] = Field(None, max_length=2000)
    body: Optional[str] = Field(None, max_length=50000)
    mandatory: Optional[bool] = None
    allow_download: Optional[bool] = None
    est_minutes: Optional[int] = Field(None, ge=1, le=1000)
    module_id: Optional[str] = None


@router.put("/materials/{material_id}")
def update_material(material_id: str, payload: MaterialUpdate, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission(MANAGE)),
                    hospital_id: str = Depends(get_hospital_id)):
    m = _material(db, hospital_id, material_id)
    m.title, m.description = payload.title.strip(), _text(payload.description)
    if m.kind == "text" and payload.body is not None:
        m.body = payload.body.strip() or m.body
    for k in ("mandatory", "allow_download"):
        if getattr(payload, k) is not None:
            setattr(m, k, getattr(payload, k))
    if "est_minutes" in payload.model_fields_set:
        m.est_minutes = payload.est_minutes
    if payload.module_id and payload.module_id != m.module_id:
        m.module_id = _target_module(db, hospital_id, m.course_id, payload.module_id)
        m.position = _next_position(db, m.module_id)
    db.commit()
    return _material_out(m)


class OrderIn(BaseModel):
    material_ids: list[str] = Field(min_length=1, max_length=200)


@router.put("/modules/{module_id}/materials/order")
def reorder_materials(module_id: str, payload: OrderIn, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_permission(MANAGE)),
                      hospital_id: str = Depends(get_hospital_id)):
    m = _module(db, hospital_id, module_id)
    materials = {x.material_id: x for x in _materials(db, m.course_id) if x.module_id == module_id}
    if set(payload.material_ids) != set(materials) or len(payload.material_ids) != len(materials):
        raise HTTPException(status_code=422, detail="Send every part of the module once.")
    for i, mid in enumerate(payload.material_ids, start=1):
        materials[mid].position = i
    db.commit()
    return {"materials": [_material_out(materials[mid]) for mid in payload.material_ids]}


@router.delete("/materials/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_material(material_id: str, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission(MANAGE)),
                    hospital_id: str = Depends(get_hospital_id)):
    m = _material(db, hospital_id, material_id)
    kind, public_id = m.kind, m.public_id
    for model in (TrainingProgress, TrainingOpen):
        db.query(model).filter(model.material_id == material_id).delete()
    db.delete(m)
    db.commit()
    if public_id:
        cloud.delete(kind, public_id)


@router.get("/materials/{material_id}/file")
def material_file(material_id: str, db: Session = Depends(get_db), current_user: dict = Depends(_either),
                  hospital_id: str = Depends(get_hospital_id)):
    """A course document: for the admin, or for someone given the course once that part is open to them."""
    m = _material(db, hospital_id, material_id)
    if not has_permissions(current_user.get("role"), MANAGE):
        e = db.query(TrainingEnrolment).filter(TrainingEnrolment.course_id == m.course_id,
                                               TrainingEnrolment.user_id == current_user["user_id"]).first()
        if not e:
            raise HTTPException(status_code=404, detail="Material not found")
        course = _course(db, hospital_id, m.course_id)
        if e.status != "Completed":
            _, part = rules.evaluate(db, course, e, today()).module_of(material_id)
            if part is None:
                raise HTTPException(status_code=404, detail="Material not found")
            if part.locked:
                raise HTTPException(status_code=423, detail=part.locked)
    if m.content is None:
        raise HTTPException(status_code=404, detail="This material has no file")
    inline = m.content_type == "application/pdf" or not m.allow_download
    return Response(content=m.content, media_type=m.content_type, headers={
        "Content-Disposition": f'{"inline" if inline else "attachment"}; filename="{m.filename}"',
        "Cache-Control": "private, no-store" if not m.allow_download else "private, max-age=3600",
        "X-Content-Type-Options": "nosniff"})


# ------------------------------------------------------------------ assessments (admin)

class AssessmentIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    module_id: Optional[str] = None            # empty: the course's final assessment
    instructions: Optional[str] = Field(None, max_length=3000)
    pass_mark: int = Field(70, ge=1, le=100)
    max_attempts: Optional[int] = Field(None, ge=1, le=20)
    time_limit_minutes: Optional[int] = Field(None, ge=1, le=300)
    shuffle_questions: bool = True
    shuffle_options: bool = True
    show_answers: bool = True
    mandatory: bool = True


def _assessment_fields(payload: AssessmentIn) -> dict:
    return {"title": payload.title.strip(), "instructions": _text(payload.instructions), "pass_mark": payload.pass_mark,
            "max_attempts": payload.max_attempts, "time_limit_minutes": payload.time_limit_minutes,
            "shuffle_questions": payload.shuffle_questions, "shuffle_options": payload.shuffle_options,
            "show_answers": payload.show_answers, "mandatory": payload.mandatory}


@router.post("/courses/{course_id}/assessments", status_code=status.HTTP_201_CREATED)
def add_assessment(course_id: str, payload: AssessmentIn, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    _course(db, hospital_id, course_id)
    module_id = None
    if payload.module_id:
        m = _module(db, hospital_id, payload.module_id)
        if m.course_id != course_id:
            raise HTTPException(status_code=404, detail="Module not found")
        module_id = m.module_id
    a = TrainingAssessment(assessment_id=new_id("ASM"), hospital_id=hospital_id, course_id=course_id,
                           module_id=module_id, created_by_name=display_name(me(db, current_user)),
                           **_assessment_fields(payload))
    db.add(a)
    db.commit()
    return _assessment_out(a, 0)


def _question_out(q: TrainingQuestion, with_answers: bool) -> dict:
    out = {"question_id": q.question_id, "kind": q.kind, "text": q.text, "options": json.loads(q.options),
           "marks": q.marks, "position": q.position}
    if with_answers:
        out.update({"correct": json.loads(q.correct), "explanation": q.explanation})
    return out


def _questions(db: Session, assessment_id: str) -> list[TrainingQuestion]:
    return (db.query(TrainingQuestion).filter(TrainingQuestion.assessment_id == assessment_id)
            .order_by(TrainingQuestion.position, TrainingQuestion.id).all())


@router.get("/assessments/{assessment_id}")
def assessment_detail(assessment_id: str, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_permission(MANAGE)),
                      hospital_id: str = Depends(get_hospital_id)):
    a = _assessment(db, hospital_id, assessment_id)
    qs = _questions(db, assessment_id)
    return {**_assessment_out(a, len(qs)), "question_list": [_question_out(q, True) for q in qs]}


@router.put("/assessments/{assessment_id}")
def update_assessment(assessment_id: str, payload: AssessmentIn, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_permission(MANAGE)),
                      hospital_id: str = Depends(get_hospital_id)):
    a = _assessment(db, hospital_id, assessment_id)
    for k, v in _assessment_fields(payload).items():
        setattr(a, k, v)
    db.commit()
    return _assessment_out(a, len(_questions(db, assessment_id)))


def _drop_assessment(db: Session, a: TrainingAssessment) -> None:
    db.query(TrainingAttempt).filter(TrainingAttempt.assessment_id == a.assessment_id).delete(synchronize_session=False)
    db.query(TrainingQuestion).filter(TrainingQuestion.assessment_id == a.assessment_id).delete(synchronize_session=False)
    db.delete(a)


@router.delete("/assessments/{assessment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assessment(assessment_id: str, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_permission(MANAGE)),
                      hospital_id: str = Depends(get_hospital_id)):
    _drop_assessment(db, _assessment(db, hospital_id, assessment_id))
    db.commit()


class QuestionIn(BaseModel):
    kind: Literal["single", "multiple", "true_false"]
    text: str = Field(min_length=3, max_length=3000)
    options: list[str] = Field(default_factory=list, max_length=8)
    correct: list[int] = Field(min_length=1, max_length=8)
    marks: int = Field(1, ge=1, le=20)
    explanation: Optional[str] = Field(None, max_length=3000)


def _question_fields(payload: QuestionIn) -> dict:
    options = ["True", "False"] if payload.kind == "true_false" else [o.strip() for o in payload.options if o.strip()]
    if len(options) < 2:
        raise HTTPException(status_code=422, detail="Options: give at least two answers to choose from")
    correct = sorted(set(payload.correct))
    if any(i < 0 or i >= len(options) for i in correct):
        raise HTTPException(status_code=422, detail="Correct answer: pick one of the options")
    if payload.kind != "multiple" and len(correct) != 1:
        raise HTTPException(status_code=422, detail="Correct answer: this kind of question has exactly one")
    return {"kind": payload.kind, "text": payload.text.strip(), "options": json.dumps(options),
            "correct": json.dumps(correct), "marks": payload.marks, "explanation": _text(payload.explanation)}


@router.post("/assessments/{assessment_id}/questions", status_code=status.HTTP_201_CREATED)
def add_question(assessment_id: str, payload: QuestionIn, db: Session = Depends(get_db),
                 current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    a = _assessment(db, hospital_id, assessment_id)
    top = db.query(func.max(TrainingQuestion.position)).filter(TrainingQuestion.assessment_id == assessment_id).scalar()
    q = TrainingQuestion(question_id=new_id("QST"), hospital_id=hospital_id, assessment_id=a.assessment_id,
                         position=(top or 0) + 1, **_question_fields(payload))
    db.add(q)
    db.commit()
    return _question_out(q, True)


def _question(db: Session, hospital_id: str, question_id: str) -> TrainingQuestion:
    q = db.query(TrainingQuestion).filter(TrainingQuestion.question_id == question_id,
                                          TrainingQuestion.hospital_id == hospital_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    return q


@router.put("/questions/{question_id}")
def update_question(question_id: str, payload: QuestionIn, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    q = _question(db, hospital_id, question_id)
    for k, v in _question_fields(payload).items():
        setattr(q, k, v)
    db.commit()
    return _question_out(q, True)


@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(question_id: str, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    db.delete(_question(db, hospital_id, question_id))
    db.commit()


# ------------------------------------------------------------------ the person's progress

def _quiz_out(q: rules.QuizState) -> dict:
    a = q.assessment
    return {**_assessment_out(a, q.questions), "attempts_used": q.attempts_used, "attempts_left": q.attempts_left,
            "best": q.best, "passed": q.passed, "blocked": q.blocked,
            "open_attempt_id": q.open_attempt.attempt_id if q.open_attempt else None}


def _progress_out(db: Session, st: rules.CourseState) -> dict:
    e, c = st.enrolment, st.course
    cert = db.query(TrainingCertificate).filter(TrainingCertificate.enrolment_id == e.enrolment_id).first()
    counted = [p for ms in st.modules for p in ms.parts if p.material.mandatory] or [p for ms in st.modules for p in ms.parts]
    return {
        **_enrolment_out(e, c, len(counted), sum(p.done for p in counted)),
        "percent": st.percent if e.status != "Completed" else 100,
        "course": _course_out(c), "locked": st.locked, "ready": st.ready, "score": st.score,
        "requirements": st.requirements,
        "modules": [{**_module_out(ms.module), "locked": ms.locked, "complete": ms.complete,
                     "parts": [{**_material_out(p.material), "done": p.done, "locked": p.locked,
                                "opened": p.opened_at is not None} for p in ms.parts],
                     "quizzes": [_quiz_out(q) for q in ms.quizzes]} for ms in st.modules],
        "final": [_quiz_out(q) for q in st.final],
        "certificate": _certificate_out(cert) if cert else None,
    }


@router.get("/enrolments/{enrolment_id}")
def enrolment_detail(enrolment_id: str, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    """One person's progress through the course, as they see it (for the admin)."""
    e = _enrolment(db, hospital_id, enrolment_id)
    c = _course(db, hospital_id, e.course_id)
    out = _progress_out(db, rules.evaluate(db, c, e, today()))
    attempts = (db.query(TrainingAttempt).filter(TrainingAttempt.enrolment_id == enrolment_id,
                                                 TrainingAttempt.submitted_at.isnot(None))
                .order_by(TrainingAttempt.submitted_at).all())
    titles = dict(db.query(TrainingAssessment.assessment_id, TrainingAssessment.title).filter(
        TrainingAssessment.course_id == e.course_id).all())
    out["attempts"] = [{"attempt_id": t.attempt_id, "assessment": titles.get(t.assessment_id), "number": t.number,
                        "submitted_at": t.submitted_at, "percent": t.percent, "passed": t.passed, "late": t.late}
                       for t in attempts]
    return out


# ------------------------------------------------------------------ enrolment actions (admin)

class NoteIn(BaseModel):
    text: Optional[str] = Field(None, max_length=2000)


@router.post("/enrolments/{enrolment_id}/withdraw")
def withdraw_enrolment(enrolment_id: str, payload: NoteIn, db: Session = Depends(get_db),
                       current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    """Stop someone's course (they left the department, for example). Their progress is kept."""
    e = _enrolment(db, hospital_id, enrolment_id)
    if e.status == "Completed":
        raise HTTPException(status_code=409, detail="This person has finished the course; the record stays.")
    e.status, e.withdrawn_at = "Withdrawn", utcnow()
    if payload.text:
        e.notes = payload.text.strip()
    db.commit()
    return _enrolment_out(e, None)


@router.post("/enrolments/{enrolment_id}/reinstate")
def reinstate_enrolment(enrolment_id: str, db: Session = Depends(get_db),
                        current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    e = _enrolment(db, hospital_id, enrolment_id)
    if e.status != "Withdrawn":
        raise HTTPException(status_code=409, detail="This course was not withdrawn.")
    e.status, e.withdrawn_at = ("In progress" if e.started_at else "Enrolled"), None
    db.commit()
    return _enrolment_out(e, None)


@router.put("/enrolments/{enrolment_id}/notes")
def enrolment_notes(enrolment_id: str, payload: NoteIn, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    e = _enrolment(db, hospital_id, enrolment_id)
    e.notes = _text(payload.text)
    db.commit()
    return _enrolment_out(e, None)


class PracticalIn(BaseModel):
    passed: bool
    result: str = Field(min_length=3, max_length=2000)


@router.post("/enrolments/{enrolment_id}/practical")
def sign_practical(enrolment_id: str, payload: PracticalIn, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    """The supervisor's record of the practical skills check: passed (signed off) or not yet."""
    e = _enrolment(db, hospital_id, enrolment_id)
    c = _course(db, hospital_id, e.course_id)
    if e.status == "Completed":
        raise HTTPException(status_code=409, detail="This course is already completed.")
    by = display_name(me(db, current_user))
    e.practical_result = payload.result.strip()
    e.practical_signed_by_name, e.practical_signed_at = (by, utcnow()) if payload.passed else (None, None)
    notify(db, hospital_id, [e.user_id], "training",
           f"Practical {'signed off' if payload.passed else 'not yet passed'}: {c.title}", e.practical_result,
           f"/training/{c.course_id}")
    db.commit()
    AuditService.log_for_user(db, current_user, "TRAINING_PRACTICAL", "/training", "POST",
                              f"{e.enrolment_id} {'passed' if payload.passed else 'not passed'}")
    return _enrolment_out(e, c)


@router.post("/enrolments/{enrolment_id}/approve")
def approve_enrolment(enrolment_id: str, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    """Approve a completion that waits for the admin: issues the Training record and certificate."""
    e = _enrolment(db, hospital_id, enrolment_id)
    if e.status != "Awaiting approval":
        raise HTTPException(status_code=409, detail="This course is not waiting for approval.")
    c = _course(db, hospital_id, e.course_id)
    by = display_name(me(db, current_user))
    e.approved_by_name, e.approved_at = by, utcnow()
    _issue(db, c, e, by)
    db.commit()
    AuditService.log_for_user(db, current_user, "TRAINING_APPROVED", "/training", "POST", e.enrolment_id)
    return _enrolment_out(e, c)


@router.post("/enrolments/{enrolment_id}/return")
def return_enrolment(enrolment_id: str, payload: NoteIn, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    """Send a completion back to the person (not approved), with the reason."""
    e = _enrolment(db, hospital_id, enrolment_id)
    if e.status != "Awaiting approval":
        raise HTTPException(status_code=409, detail="This course is not waiting for approval.")
    c = _course(db, hospital_id, e.course_id)
    e.status, e.submitted_at = "In progress", None
    notify(db, hospital_id, [e.user_id], "training", f"Training not approved yet: {c.title}",
           _text(payload.text), f"/training/{c.course_id}")
    db.commit()
    return _enrolment_out(e, c)


@router.post("/enrolments/{enrolment_id}/assessments/{assessment_id}/reset")
def reset_attempts(enrolment_id: str, assessment_id: str, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    """Give someone who used all their attempts a fresh set (their past results are cleared)."""
    e = _enrolment(db, hospital_id, enrolment_id)
    a = _assessment(db, hospital_id, assessment_id)
    if a.course_id != e.course_id:
        raise HTTPException(status_code=404, detail="Assessment not found")
    n = db.query(TrainingAttempt).filter(TrainingAttempt.enrolment_id == enrolment_id,
                                         TrainingAttempt.assessment_id == assessment_id).delete()
    db.commit()
    AuditService.log_for_user(db, current_user, "TRAINING_ATTEMPTS_RESET", "/training", "POST",
                              f"{enrolment_id} {assessment_id}: {n}")
    return {"cleared": n}


# ------------------------------------------------------------------ certificates

def _issue(db: Session, c: TrainingCourse, e: TrainingEnrolment, by_name: Optional[str]) -> None:
    """Completed: the Training record (with expiry) and, if the course gives one, the certificate. Not committed."""
    hospital = db.query(Hospital).filter(Hospital.hospital_id == c.hospital_id).first()
    issued = date.fromisoformat(today())
    expires = add_months(issued, c.validity_months).isoformat() if c.validity_months else None
    cred = StaffCredential(
        credential_id=new_id("CRD"), hospital_id=c.hospital_id, user_id=e.user_id, staff_name=e.staff_name,
        kind="Training", name=c.title, issuer=hospital.name if hospital else None, issued_on=issued.isoformat(),
        expires_on=expires, notes="Completed in Welbody", course_id=c.course_id)
    db.add(cred)
    e.status, e.completed_at, e.credential_id = "Completed", utcnow(), cred.credential_id
    e.submitted_at = e.submitted_at or e.completed_at
    message = "It is now in your licences and training."
    if c.certificate:
        number = f"{(c.code or 'TRN').upper()}-{issued.year}-{secrets.token_hex(3).upper()}"
        cred.number = number
        db.add(TrainingCertificate(
            certificate_id=new_id("CRT"), number=number, verify_code=secrets.token_urlsafe(15)[:20],
            hospital_id=c.hospital_id, enrolment_id=e.enrolment_id, course_id=c.course_id, user_id=e.user_id,
            credential_id=cred.credential_id, staff_name=e.staff_name, staff_role=e.staff_role, course_title=c.title,
            score=e.final_score, issued_on=issued.isoformat(), expires_on=expires, issued_by_name=by_name,
            approved_by_name=e.approved_by_name))
        message = f"Certificate {number} is ready to download."
    notify(db, c.hospital_id, [e.user_id], "training", f"Training completed: {c.title}", message,
           f"/training/{c.course_id}")


@router.get("/certificates")
def list_certificates(course_id: Optional[str] = None, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    q = db.query(TrainingCertificate).filter(TrainingCertificate.hospital_id == hospital_id)
    if course_id:
        q = q.filter(TrainingCertificate.course_id == course_id)
    return {"certificates": [_certificate_out(c) for c in q.order_by(TrainingCertificate.created_at.desc()).all()]}


class RevokeIn(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


@router.post("/certificates/{certificate_id}/revoke")
def revoke_certificate(certificate_id: str, payload: RevokeIn, db: Session = Depends(get_db),
                       current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    """Withdraw a certificate (issued in error, or misconduct). Verification then shows it as revoked."""
    c = db.query(TrainingCertificate).filter(TrainingCertificate.certificate_id == certificate_id,
                                             TrainingCertificate.hospital_id == hospital_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Certificate not found")
    if c.status == "Revoked":
        raise HTTPException(status_code=409, detail="Already revoked.")
    c.status, c.revoked_reason, c.revoked_at = "Revoked", payload.reason.strip(), utcnow()
    c.revoked_by_name = display_name(me(db, current_user))
    cred = db.query(StaffCredential).filter(StaffCredential.credential_id == c.credential_id).first()
    if cred:  # the Training record stops counting as valid
        cred.expires_on = (date.fromisoformat(today()) - timedelta(days=1)).isoformat()
        cred.notes = f"Certificate revoked: {c.revoked_reason}"[:2000]
    notify(db, hospital_id, [c.user_id], "training", f"Certificate revoked: {c.course_title}", c.revoked_reason, "/credentials")
    db.commit()
    AuditService.log_for_user(db, current_user, "TRAINING_CERTIFICATE_REVOKED", "/training", "POST", c.number)
    return _certificate_out(c)


@router.get("/verify/{code}")
def verify_certificate(code: str, db: Session = Depends(get_db)):
    """Public: anyone holding the certificate (or its QR code) can check it is genuine and still valid."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,40}", code):
        raise HTTPException(status_code=404, detail="No certificate matches this code.")
    with system_access(db):
        c = db.query(TrainingCertificate).filter(TrainingCertificate.verify_code == code).first()
        hospital = db.query(Hospital).filter(Hospital.hospital_id == c.hospital_id).first() if c else None
    if not c:
        raise HTTPException(status_code=404, detail="No certificate matches this code.")
    state = "Revoked" if c.status == "Revoked" else ("Expired" if c.expires_on and c.expires_on < today() else "Valid")
    return {"state": state, "number": c.number, "staff_name": c.staff_name, "course_title": c.course_title,
            "hospital_name": hospital.name if hospital else None, "issued_on": c.issued_on, "expires_on": c.expires_on,
            "score": c.score, "revoked_on": c.revoked_at.date().isoformat() if c.revoked_at else None}


# ------------------------------------------------------------------ my training (staff)

def _ensure_enrolled(db: Session, user: User) -> None:
    """Give a newly joined person the published courses meant for them."""
    courses = db.query(TrainingCourse).filter(TrainingCourse.hospital_id == user.hospital_id,
                                              TrainingCourse.status == "Published").all()
    added = sum(_enrol(db, c, [user], c.created_by_name) for c in courses if _in_audience(c, user))
    if added:
        db.commit()


def _visible(c: TrainingCourse, e: TrainingEnrolment) -> bool:
    return c.status == "Published" or e.status == "Completed"


@router.get("/mine")
def my_training(db: Session = Depends(get_db), current_user: dict = Depends(require_permission(TAKE)),
                hospital_id: str = Depends(get_hospital_id)):
    user = me(db, current_user)
    _ensure_enrolled(db, user)
    enrolments = db.query(TrainingEnrolment).filter(TrainingEnrolment.hospital_id == hospital_id,
                                                    TrainingEnrolment.user_id == user.user_id,
                                                    TrainingEnrolment.status != "Withdrawn").all()
    courses = {c.course_id: c for c in db.query(TrainingCourse).filter(
        TrainingCourse.course_id.in_([e.course_id for e in enrolments] or [""]))}
    out = []
    for e in enrolments:
        c = courses.get(e.course_id)
        if not c or not _visible(c, e):
            continue
        counted, done = _counts(db, c.course_id)
        out.append({**_enrolment_out(e, c, len(counted), done.get(e.enrolment_id, 0)), "course": _course_out(c)})
    order = {"Overdue": 0, "In progress": 1, "Not started": 2, "Awaiting approval": 3, "Completed": 4}
    out.sort(key=lambda x: (order.get(x["state"], 5), x["due_on"] or "9999", x["course"]["title"]))
    return {"training": out}


def _my_enrolment(db: Session, hospital_id: str, course_id: str, user_id: str) -> tuple[TrainingCourse, TrainingEnrolment]:
    e = db.query(TrainingEnrolment).filter(TrainingEnrolment.course_id == course_id,
                                           TrainingEnrolment.hospital_id == hospital_id,
                                           TrainingEnrolment.user_id == user_id).first()
    c = db.query(TrainingCourse).filter(TrainingCourse.course_id == course_id,
                                        TrainingCourse.hospital_id == hospital_id).first()
    if not e or not c or e.status == "Withdrawn" or not _visible(c, e):
        raise HTTPException(status_code=404, detail="This course has not been given to you.")
    return c, e


@router.get("/mine/{course_id}")
def my_course(course_id: str, db: Session = Depends(get_db), current_user: dict = Depends(require_permission(TAKE)),
              hospital_id: str = Depends(get_hospital_id)):
    c, e = _my_enrolment(db, hospital_id, course_id, current_user["user_id"])
    return _progress_out(db, rules.evaluate(db, c, e, today()))


def _working(db: Session, hospital_id: str, enrolment_id: str, current_user: dict) -> rules.CourseState:
    """The person's own course state, for an action that changes progress."""
    e = _own_enrolment(db, hospital_id, enrolment_id, current_user)
    c, _ = _my_enrolment(db, hospital_id, e.course_id, current_user["user_id"])
    if e.status in ("Completed", "Awaiting approval"):
        raise HTTPException(status_code=409, detail="This course is already finished.")
    st = rules.evaluate(db, c, e, today())
    if st.locked:
        raise HTTPException(status_code=423, detail=st.locked)
    return st


def _started(e: TrainingEnrolment) -> None:
    e.started_at = e.started_at or utcnow()
    if e.status == "Enrolled":
        e.status = "In progress"


@router.post("/enrolments/{enrolment_id}/materials/{material_id}/open")
def open_material(enrolment_id: str, material_id: str, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(TAKE)), hospital_id: str = Depends(get_hospital_id)):
    """The person starts a part (needed before it can be marked done)."""
    st = _working(db, hospital_id, enrolment_id, current_user)
    _, part = st.module_of(material_id)
    if part is None:
        raise HTTPException(status_code=404, detail="Material not found")
    if part.locked:
        raise HTTPException(status_code=423, detail=part.locked)
    if part.opened_at is None:
        db.add(TrainingOpen(hospital_id=hospital_id, enrolment_id=enrolment_id, material_id=material_id))
    _started(st.enrolment)
    db.commit()
    return {"opened": True}


@router.post("/enrolments/{enrolment_id}/materials/{material_id}/done")
def mark_done(enrolment_id: str, material_id: str, db: Session = Depends(get_db),
              current_user: dict = Depends(require_permission(TAKE)), hospital_id: str = Depends(get_hospital_id)):
    st = _working(db, hospital_id, enrolment_id, current_user)
    _, part = st.module_of(material_id)
    if part is None:
        raise HTTPException(status_code=404, detail="Material not found")
    if not part.done:
        why = rules.can_mark_done(part, utcnow())
        if why:
            raise HTTPException(status_code=423, detail=why)
        db.add(TrainingProgress(hospital_id=hospital_id, enrolment_id=enrolment_id, material_id=material_id))
        _started(st.enrolment)
        db.commit()
    return {"done": True}


@router.post("/enrolments/{enrolment_id}/assessments/{assessment_id}/start")
def start_attempt(enrolment_id: str, assessment_id: str, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(TAKE)), hospital_id: str = Depends(get_hospital_id)):
    """Begin (or carry on with) an attempt: the questions, without their answers."""
    st = _working(db, hospital_id, enrolment_id, current_user)
    q = st.quiz(assessment_id)
    if q is None:
        raise HTTPException(status_code=404, detail="Assessment not found")
    now = utcnow()
    t = q.open_attempt
    if t and t.deadline_at and now > t.deadline_at + LATE_GRACE:
        _grade(db, t, q.assessment, {}, now)          # time ran out with nothing sent: it counts as an attempt
        db.commit()
        st = rules.evaluate(db, st.course, st.enrolment, today())
        q, t = st.quiz(assessment_id), None
    if t is None:
        if q.blocked:
            raise HTTPException(status_code=423, detail=q.blocked)
        a = q.assessment
        questions = _questions(db, assessment_id)
        order = [x.question_id for x in questions]
        if a.shuffle_questions:
            random.shuffle(order)
        options = {}
        for x in questions:
            idx = list(range(len(json.loads(x.options))))
            if a.shuffle_options and x.kind != "true_false":
                random.shuffle(idx)
            options[x.question_id] = idx
        t = TrainingAttempt(attempt_id=new_id("ATT"), hospital_id=hospital_id, enrolment_id=enrolment_id,
                            assessment_id=assessment_id, number=q.attempts_used + 1, started_at=now,
                            deadline_at=now + timedelta(minutes=a.time_limit_minutes) if a.time_limit_minutes else None,
                            layout=json.dumps({"order": order, "options": options}))
        db.add(t)
        _started(st.enrolment)
        db.commit()
    return _attempt_out(db, t, q.assessment, now)


def _attempt_out(db: Session, t: TrainingAttempt, a: TrainingAssessment, now: datetime) -> dict:
    layout = json.loads(t.layout)
    by_id = {x.question_id: x for x in _questions(db, a.assessment_id)}
    questions = []
    for qid in layout["order"]:
        x = by_id.get(qid)
        if not x:
            continue
        texts = json.loads(x.options)
        questions.append({"question_id": qid, "kind": x.kind, "text": x.text, "marks": x.marks,
                          "options": [{"index": i, "text": texts[i]} for i in layout["options"].get(qid, []) if i < len(texts)]})
    left = max(0, int((t.deadline_at - now).total_seconds())) if t.deadline_at else None
    return {"attempt_id": t.attempt_id, "assessment_id": a.assessment_id, "title": a.title,
            "instructions": a.instructions, "number": t.number, "pass_mark": a.pass_mark,
            "time_limit_minutes": a.time_limit_minutes, "seconds_left": left, "questions": questions}


def _grade(db: Session, t: TrainingAttempt, a: TrainingAssessment, answers: dict[str, list[int]],
           now: datetime) -> list[dict]:
    """Score an attempt: a question earns its marks only when exactly the right options are chosen."""
    layout = json.loads(t.layout)
    by_id = {x.question_id: x for x in _questions(db, a.assessment_id)}
    score = total = 0
    review = []
    for qid in layout["order"]:
        x = by_id.get(qid)
        if not x:
            continue
        correct = sorted(json.loads(x.correct))
        chosen = sorted(set(int(i) for i in answers.get(qid, []) if isinstance(i, int)))
        right = chosen == correct
        total += x.marks
        score += x.marks if right else 0
        review.append({"question_id": qid, "text": x.text, "options": json.loads(x.options), "chosen": chosen,
                       "correct": correct, "right": right, "explanation": x.explanation})
    t.late = bool(t.deadline_at and now > t.deadline_at + LATE_GRACE)
    t.answers = json.dumps(answers)
    t.score, t.total = score, total
    t.percent = round(100 * score / total) if total else 0
    t.passed = not t.late and t.percent >= a.pass_mark
    t.submitted_at = now
    return review


class SubmitIn(BaseModel):
    answers: dict[str, list[int]] = Field(default_factory=dict)


@router.post("/attempts/{attempt_id}/submit")
def submit_attempt(attempt_id: str, payload: SubmitIn, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission(TAKE)), hospital_id: str = Depends(get_hospital_id)):
    t = db.query(TrainingAttempt).filter(TrainingAttempt.attempt_id == attempt_id,
                                         TrainingAttempt.hospital_id == hospital_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Attempt not found")
    e = _own_enrolment(db, hospital_id, t.enrolment_id, current_user)
    if t.submitted_at:
        raise HTTPException(status_code=409, detail="This attempt was already sent.")
    if e.status in ("Completed", "Awaiting approval", "Withdrawn"):
        raise HTTPException(status_code=409, detail="This course is already finished.")
    a = _assessment(db, hospital_id, t.assessment_id)
    review = _grade(db, t, a, payload.answers, utcnow())
    db.commit()
    c = _course(db, hospital_id, e.course_id)
    q = rules.evaluate(db, c, e, today()).quiz(a.assessment_id)
    return {"attempt_id": t.attempt_id, "percent": t.percent, "score": t.score, "total": t.total, "passed": t.passed,
            "late": t.late, "pass_mark": a.pass_mark, "attempts_left": q.attempts_left if q else None,
            "review": review if a.show_answers else None}


@router.post("/enrolments/{enrolment_id}/complete")
def complete_course(enrolment_id: str, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission(TAKE)),
                    hospital_id: str = Depends(get_hospital_id)):
    """Finish the course: every completion rule of the course must be met."""
    e = _own_enrolment(db, hospital_id, enrolment_id, current_user)
    c, _ = _my_enrolment(db, hospital_id, e.course_id, current_user["user_id"])
    if e.status in ("Completed", "Awaiting approval"):
        return _enrolment_out(e, c)
    st = rules.evaluate(db, c, e, today())
    if st.locked:
        raise HTTPException(status_code=423, detail=st.locked)
    if not st.ready:
        left = [r["label"] for r in st.requirements if not r["met"]]
        raise HTTPException(status_code=422, detail="Not finished yet. Still needed: " + "; ".join(left) + ".")
    e.final_score = st.score
    e.submitted_at = utcnow()
    if c.require_approval:
        e.status = "Awaiting approval"
        notify(db, hospital_id, _admins(db, hospital_id), "training", f"Training to approve: {c.title}",
               f"{e.staff_name} has finished it.", f"/training/{c.course_id}")
    else:
        _issue(db, c, e, c.created_by_name)
    db.commit()
    AuditService.log_for_user(db, current_user, "TRAINING_COMPLETED", "/training", "POST", f"{c.course_id} {e.enrolment_id}")
    return _enrolment_out(e, c)
