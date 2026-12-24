"""
Training courses: the admin builds a course (documents, videos, pictures, links), gives it
to roles or to named people, and follows progress; staff work through the materials and
complete the course, which adds a Training record to their licences and training and
gives them a certificate.

Documents (PDF, PowerPoint) are stored in this database and served only to the hospital's
staff. Videos and pictures go to Cloudinary (see app/services/cloudinary_service.py).
"""
import re
import zipfile
from datetime import date, timedelta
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
from app.models.hospital import Hospital
from app.models.operations import StaffCredential
from app.models.training import TrainingCourse, TrainingEnrolment, TrainingMaterial, TrainingProgress
from app.models.user import User
from app.services import cloudinary_service as cloud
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


# ------------------------------------------------------------------ helpers

def _roles(value: Optional[str]) -> list[str]:
    return [r for r in (value or "").split(",") if r]


def _course(db: Session, hospital_id: str, course_id: str) -> TrainingCourse:
    c = db.query(TrainingCourse).filter(TrainingCourse.course_id == course_id,
                                        TrainingCourse.hospital_id == hospital_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Course not found")
    return c


def _materials(db: Session, course_id: str) -> list[TrainingMaterial]:
    return (db.query(TrainingMaterial).filter(TrainingMaterial.course_id == course_id)
            .order_by(TrainingMaterial.position, TrainingMaterial.id).all())


def _material(db: Session, hospital_id: str, material_id: str) -> TrainingMaterial:
    m = db.query(TrainingMaterial).filter(TrainingMaterial.material_id == material_id,
                                          TrainingMaterial.hospital_id == hospital_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Material not found")
    return m


def _material_out(m: TrainingMaterial) -> dict:
    out = {"material_id": m.material_id, "kind": m.kind, "title": m.title, "description": m.description,
           "position": m.position, "filename": m.filename, "size": m.size, "content_type": m.content_type,
           "duration_seconds": m.duration_seconds, "url": None, "url_low": None, "poster": None}
    if m.kind in ("video", "image") and m.public_id:
        out.update(cloud.delivery_urls(m.kind, m.public_id, m.version, m.file_format))
    elif m.kind == "link":
        out["url"] = m.url
    return out


def _cover(c: TrainingCourse) -> Optional[str]:
    if not c.cover_public_id:
        return None
    return cloud.delivery_urls("image", c.cover_public_id, c.cover_version, None).get("poster")


def _course_out(c: TrainingCourse, materials: Optional[int] = None) -> dict:
    return {"course_id": c.course_id, "title": c.title, "description": c.description, "audience": _roles(c.audience),
            "mandatory": c.mandatory, "due_days": c.due_days, "validity_months": c.validity_months,
            "status": c.status, "cover": _cover(c), "created_by": c.created_by_name, "published_at": c.published_at,
            "created_at": c.created_at, "materials": materials}


def add_months(d: date, months: int) -> date:
    """The same day `months` later (the month's last day when it has fewer days)."""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    return date(year, month, min(d.day, (nxt - timedelta(days=1)).day))


def _due(course: TrainingCourse) -> Optional[str]:
    return (date.fromisoformat(today()) + timedelta(days=course.due_days)).isoformat() if course.due_days else None


def _enrol(db: Session, course: TrainingCourse, people: list[User], by_name: Optional[str]) -> int:
    """Give the course to these people (once each) and tell them. Not committed."""
    have = {u for (u,) in db.query(TrainingEnrolment.user_id).filter(TrainingEnrolment.course_id == course.course_id)}
    new = [p for p in people if p.user_id not in have and p.role != "ADMIN"]
    for p in new:
        db.add(TrainingEnrolment(enrolment_id=new_id("ENR"), hospital_id=course.hospital_id, course_id=course.course_id,
                                 user_id=p.user_id, staff_name=display_name(p), staff_role=p.role,
                                 assigned_by_name=by_name, due_on=_due(course)))
    due = _due(course)
    notify(db, course.hospital_id, [p.user_id for p in new], "training",
           f"{'Required training' if course.mandatory else 'New training'}: {course.title}",
           f"Finish by {due}" if due else None, f"/training/{course.course_id}")
    return len(new)


def _audience_staff(db: Session, course: TrainingCourse) -> list[User]:
    roles = _roles(course.audience)
    if not roles:
        return []
    return db.query(User).filter(User.hospital_id == course.hospital_id, User.is_active.is_(True),
                                 User.role.in_(roles)).all()


def _enrolment_for(db: Session, hospital_id: str, enrolment_id: str, current_user: dict) -> TrainingEnrolment:
    e = db.query(TrainingEnrolment).filter(TrainingEnrolment.enrolment_id == enrolment_id,
                                           TrainingEnrolment.hospital_id == hospital_id).first()
    if not e or (e.user_id != current_user["user_id"] and not has_permissions(current_user.get("role"), MANAGE)):
        raise HTTPException(status_code=404, detail="Training not found")
    return e


def _done_ids(db: Session, enrolment_id: str) -> set[str]:
    return {m for (m,) in db.query(TrainingProgress.material_id).filter(TrainingProgress.enrolment_id == enrolment_id)}


def _enrolment_out(e: TrainingEnrolment, total: int, done: int) -> dict:
    state = ("Completed" if e.completed_at else
             "Overdue" if e.due_on and e.due_on < today() else
             "In progress" if done or e.started_at else "Not started")
    return {"enrolment_id": e.enrolment_id, "course_id": e.course_id, "user_id": e.user_id, "staff_name": e.staff_name,
            "staff_role": e.staff_role, "assigned_by": e.assigned_by_name, "due_on": e.due_on,
            "started_at": e.started_at, "completed_at": e.completed_at, "credential_id": e.credential_id,
            "materials_done": done, "materials_total": total, "state": state}


def _either(current_user: dict = Depends(get_current_user)) -> dict:
    """Staff who take training, or the admin who manages it."""
    role = current_user.get("role")
    if not (has_permissions(role, TAKE) or has_permissions(role, MANAGE)):
        raise HTTPException(status_code=403, detail="You do not have permission to perform this action")
    return current_user


# ------------------------------------------------------------------ media (Cloudinary)

@router.get("/media/config")
def media_config(current_user: dict = Depends(require_permission(MANAGE))):
    return {"cloudinary": cloud.enabled(), "max_file_mb": settings.TRAINING_FILE_MAX_MB,
            "video_formats": cloud.FORMATS["video"], "image_formats": cloud.FORMATS["image"]}


class SignatureIn(BaseModel):
    kind: Literal["video", "image"]


@router.post("/media/signature")
def media_signature(payload: SignatureIn, current_user: dict = Depends(require_permission(MANAGE)),
                    hospital_id: str = Depends(get_hospital_id)):
    if not cloud.enabled():
        raise HTTPException(status_code=503, detail="Video and picture uploads are not set up. Add CLOUDINARY_URL "
                                                    "on the server, or add the video as a link.")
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
    description: Optional[str] = Field(None, max_length=5000)
    audience: list[str] = Field(default_factory=list)
    mandatory: bool = False
    due_days: Optional[int] = Field(None, ge=1, le=365)
    validity_months: Optional[int] = Field(None, ge=1, le=120)


def _course_fields(payload: CourseIn) -> dict:
    roles = sorted(set(payload.audience))
    bad = [r for r in roles if r not in STAFF_ROLES]
    if bad:
        raise HTTPException(status_code=422, detail=f"Audience: unknown role {', '.join(bad)}")
    return {"title": payload.title.strip(), "description": (payload.description or "").strip() or None,
            "audience": ",".join(roles), "mandatory": payload.mandatory, "due_days": payload.due_days,
            "validity_months": payload.validity_months}


@router.get("/courses")
def list_courses(db: Session = Depends(get_db), current_user: dict = Depends(require_permission(MANAGE)),
                 hospital_id: str = Depends(get_hospital_id)):
    courses = (db.query(TrainingCourse).filter(TrainingCourse.hospital_id == hospital_id)
               .order_by(TrainingCourse.created_at.desc(), TrainingCourse.id.desc()).all())
    counts = dict(db.query(TrainingMaterial.course_id, func.count(TrainingMaterial.id))
                  .filter(TrainingMaterial.hospital_id == hospital_id).group_by(TrainingMaterial.course_id).all())
    enrolments = db.query(TrainingEnrolment).filter(TrainingEnrolment.hospital_id == hospital_id).all()
    now = today()
    out = []
    for c in courses:
        mine = [e for e in enrolments if e.course_id == c.course_id]
        out.append({**_course_out(c, counts.get(c.course_id, 0)), "enrolled": len(mine),
                    "completed": sum(1 for e in mine if e.completed_at),
                    "overdue": sum(1 for e in mine if not e.completed_at and e.due_on and e.due_on < now)})
    return {"courses": out, "cloudinary": cloud.enabled()}


@router.post("/courses", status_code=status.HTTP_201_CREATED)
def create_course(payload: CourseIn, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE)),
                  hospital_id: str = Depends(get_hospital_id)):
    c = TrainingCourse(course_id=new_id("CRS"), hospital_id=hospital_id, status="Draft",
                       created_by_name=display_name(me(db, current_user)), **_course_fields(payload))
    db.add(c)
    db.commit()
    AuditService.log_for_user(db, current_user, "TRAINING_COURSE_CREATED", "/training/courses", "POST", c.course_id)
    return _course_out(c, 0)


@router.get("/courses/{course_id}")
def course_detail(course_id: str, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE)),
                  hospital_id: str = Depends(get_hospital_id)):
    c = _course(db, hospital_id, course_id)
    materials = _materials(db, course_id)
    enrolments = (db.query(TrainingEnrolment).filter(TrainingEnrolment.course_id == course_id)
                  .order_by(TrainingEnrolment.staff_name).all())
    done = dict(db.query(TrainingProgress.enrolment_id, func.count(TrainingProgress.id))
                .join(TrainingMaterial, TrainingMaterial.material_id == TrainingProgress.material_id)
                .filter(TrainingMaterial.course_id == course_id).group_by(TrainingProgress.enrolment_id).all())
    return {**_course_out(c, len(materials)), "material_list": [_material_out(m) for m in materials],
            "enrolments": [_enrolment_out(e, len(materials), done.get(e.enrolment_id, 0)) for e in enrolments],
            "cloudinary": cloud.enabled()}


@router.put("/courses/{course_id}")
def update_course(course_id: str, payload: CourseIn, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE)),
                  hospital_id: str = Depends(get_hospital_id)):
    c = _course(db, hospital_id, course_id)
    for k, v in _course_fields(payload).items():
        setattr(c, k, v)
    added = _enrol(db, c, _audience_staff(db, c), display_name(me(db, current_user))) if c.status == "Published" else 0
    db.commit()
    return {**_course_out(c, len(_materials(db, course_id))), "newly_enrolled": added}


@router.post("/courses/{course_id}/publish")
def publish_course(course_id: str, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission(MANAGE)),
                   hospital_id: str = Depends(get_hospital_id)):
    """Make the course available and give it to everyone in its audience."""
    c = _course(db, hospital_id, course_id)
    if not _materials(db, course_id):
        raise HTTPException(status_code=422, detail="Add at least one document, video or link before publishing.")
    c.status = "Published"
    c.published_at = c.published_at or utcnow()
    added = _enrol(db, c, _audience_staff(db, c), display_name(me(db, current_user)))
    db.commit()
    AuditService.log_for_user(db, current_user, "TRAINING_COURSE_PUBLISHED", "/training/courses", "POST",
                              f"{c.course_id}: {added} enrolled")
    return {**_course_out(c), "newly_enrolled": added}


@router.post("/courses/{course_id}/archive")
def archive_course(course_id: str, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission(MANAGE)),
                   hospital_id: str = Depends(get_hospital_id)):
    """Hide the course from new staff; finished records and certificates stay."""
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
    people = db.query(User).filter(User.hospital_id == hospital_id, User.is_active.is_(True),
                                   User.user_id.in_(payload.user_ids)).all()
    if len(people) != len(set(payload.user_ids)):
        raise HTTPException(status_code=404, detail="Staff member not found")
    added = _enrol(db, c, people, display_name(me(db, current_user)))
    db.commit()
    return {"newly_enrolled": added}


@router.delete("/enrolments/{enrolment_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_enrolment(enrolment_id: str, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_permission(MANAGE)),
                     hospital_id: str = Depends(get_hospital_id)):
    e = _enrolment_for(db, hospital_id, enrolment_id, current_user)
    if e.completed_at:
        raise HTTPException(status_code=409, detail="This person has finished the course; the record stays.")
    db.query(TrainingProgress).filter(TrainingProgress.enrolment_id == e.enrolment_id).delete()
    db.delete(e)
    db.commit()


@router.delete("/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(course_id: str, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE)),
                  hospital_id: str = Depends(get_hospital_id)):
    c = _course(db, hospital_id, course_id)
    if db.query(TrainingEnrolment).filter(TrainingEnrolment.course_id == course_id,
                                          TrainingEnrolment.completed_at.isnot(None)).first():
        raise HTTPException(status_code=409, detail="Staff have finished this course. Archive it instead, so their "
                                                    "records and certificates stay.")
    media = [(m.kind, m.public_id) for m in _materials(db, course_id) if m.public_id]
    if c.cover_public_id:
        media.append(("image", c.cover_public_id))
    enrolment_ids = [e for (e,) in db.query(TrainingEnrolment.enrolment_id).filter(TrainingEnrolment.course_id == course_id)]
    if enrolment_ids:
        db.query(TrainingProgress).filter(TrainingProgress.enrolment_id.in_(enrolment_ids)).delete(synchronize_session=False)
    db.query(TrainingEnrolment).filter(TrainingEnrolment.course_id == course_id).delete(synchronize_session=False)
    db.query(TrainingMaterial).filter(TrainingMaterial.course_id == course_id).delete(synchronize_session=False)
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


# ------------------------------------------------------------------ materials (admin)

def _next_position(db: Session, course_id: str) -> int:
    top = db.query(func.max(TrainingMaterial.position)).filter(TrainingMaterial.course_id == course_id).scalar()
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


@router.post("/courses/{course_id}/materials/file", status_code=status.HTTP_201_CREATED)
async def add_document(course_id: str, request: Request, title: str = Query(..., min_length=2, max_length=200),
                       filename: str = Query("document", max_length=200),
                       description: Optional[str] = Query(None, max_length=2000),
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
    m = TrainingMaterial(material_id=new_id("MAT"), hospital_id=hospital_id, course_id=course_id,
                         position=_next_position(db, course_id), kind=kind, title=title.strip(),
                         description=(description or "").strip() or None, filename=f"{base}.{ext}",
                         content_type=mime, size=len(data), content=data)
    db.add(m)
    db.commit()
    return _material_out(m)


class MediaMaterialIn(UploadedMedia):
    kind: Literal["video", "image"]
    title: str = Field(min_length=2, max_length=200)
    description: Optional[str] = Field(None, max_length=2000)


@router.post("/courses/{course_id}/materials/media", status_code=status.HTTP_201_CREATED)
def add_media(course_id: str, payload: MediaMaterialIn, db: Session = Depends(get_db),
              current_user: dict = Depends(require_permission(MANAGE)), hospital_id: str = Depends(get_hospital_id)):
    """A video or picture the browser has just uploaded to Cloudinary."""
    _course(db, hospital_id, course_id)
    _checked(hospital_id, payload)
    m = TrainingMaterial(material_id=new_id("MAT"), hospital_id=hospital_id, course_id=course_id,
                         position=_next_position(db, course_id), kind=payload.kind, title=payload.title.strip(),
                         description=(payload.description or "").strip() or None, public_id=payload.public_id,
                         version=payload.version, file_format=(payload.format or "")[:20] or None,
                         duration_seconds=round(payload.duration) if payload.duration else None)
    db.add(m)
    db.commit()
    return _material_out(m)


class LinkIn(BaseModel):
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
    m = TrainingMaterial(material_id=new_id("MAT"), hospital_id=hospital_id, course_id=course_id,
                         position=_next_position(db, course_id), kind="link", title=payload.title.strip(),
                         description=(payload.description or "").strip() or None, url=payload.url.strip())
    db.add(m)
    db.commit()
    return _material_out(m)


class MaterialUpdate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: Optional[str] = Field(None, max_length=2000)


@router.put("/materials/{material_id}")
def update_material(material_id: str, payload: MaterialUpdate, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission(MANAGE)),
                    hospital_id: str = Depends(get_hospital_id)):
    m = _material(db, hospital_id, material_id)
    m.title, m.description = payload.title.strip(), (payload.description or "").strip() or None
    db.commit()
    return _material_out(m)


class OrderIn(BaseModel):
    material_ids: list[str] = Field(min_length=1, max_length=200)


@router.put("/courses/{course_id}/materials/order")
def reorder_materials(course_id: str, payload: OrderIn, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_permission(MANAGE)),
                      hospital_id: str = Depends(get_hospital_id)):
    _course(db, hospital_id, course_id)
    materials = {m.material_id: m for m in _materials(db, course_id)}
    if set(payload.material_ids) != set(materials):
        raise HTTPException(status_code=422, detail="Send every material of the course once.")
    for i, mid in enumerate(payload.material_ids, start=1):
        materials[mid].position = i
    db.commit()
    return {"materials": [_material_out(m) for m in _materials(db, course_id)]}


@router.delete("/materials/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_material(material_id: str, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission(MANAGE)),
                    hospital_id: str = Depends(get_hospital_id)):
    m = _material(db, hospital_id, material_id)
    kind, public_id = m.kind, m.public_id
    db.query(TrainingProgress).filter(TrainingProgress.material_id == material_id).delete()
    db.delete(m)
    db.commit()
    if public_id:
        cloud.delete(kind, public_id)


@router.get("/materials/{material_id}/file")
def material_file(material_id: str, db: Session = Depends(get_db), current_user: dict = Depends(_either),
                  hospital_id: str = Depends(get_hospital_id)):
    """A course document: for the admin, or for someone the course was given to."""
    m = _material(db, hospital_id, material_id)
    if not has_permissions(current_user.get("role"), MANAGE) and not db.query(TrainingEnrolment).filter(
            TrainingEnrolment.course_id == m.course_id, TrainingEnrolment.user_id == current_user["user_id"]).first():
        raise HTTPException(status_code=404, detail="Material not found")
    if m.content is None:
        raise HTTPException(status_code=404, detail="This material has no file")
    inline = m.content_type == "application/pdf"
    return Response(content=m.content, media_type=m.content_type, headers={
        "Content-Disposition": f'{"inline" if inline else "attachment"}; filename="{m.filename}"',
        "Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


# ------------------------------------------------------------------ my training (staff)

def _ensure_enrolled(db: Session, user: User) -> None:
    """Give a newly joined person the published courses meant for their role."""
    courses = db.query(TrainingCourse).filter(TrainingCourse.hospital_id == user.hospital_id,
                                              TrainingCourse.status == "Published").all()
    added = sum(_enrol(db, c, [user], c.created_by_name) for c in courses if user.role in _roles(c.audience))
    if added:
        db.commit()


@router.get("/mine")
def my_training(db: Session = Depends(get_db), current_user: dict = Depends(require_permission(TAKE)),
                hospital_id: str = Depends(get_hospital_id)):
    user = me(db, current_user)
    _ensure_enrolled(db, user)
    enrolments = db.query(TrainingEnrolment).filter(TrainingEnrolment.hospital_id == hospital_id,
                                                    TrainingEnrolment.user_id == user.user_id).all()
    courses = {c.course_id: c for c in db.query(TrainingCourse).filter(
        TrainingCourse.course_id.in_([e.course_id for e in enrolments] or [""]))}
    totals = dict(db.query(TrainingMaterial.course_id, func.count(TrainingMaterial.id))
                  .filter(TrainingMaterial.course_id.in_(list(courses) or [""])).group_by(TrainingMaterial.course_id).all())
    out = []
    for e in enrolments:
        c = courses.get(e.course_id)
        if not c or (c.status == "Archived" and not e.completed_at):
            continue
        out.append({**_enrolment_out(e, totals.get(c.course_id, 0), len(_done_ids(db, e.enrolment_id))),
                    "course": _course_out(c)})
    order = {"Overdue": 0, "In progress": 1, "Not started": 2, "Completed": 3}
    out.sort(key=lambda x: (order[x["state"]], x["due_on"] or "9999", x["course"]["title"]))
    return {"training": out}


@router.get("/mine/{course_id}")
def my_course(course_id: str, db: Session = Depends(get_db), current_user: dict = Depends(require_permission(TAKE)),
              hospital_id: str = Depends(get_hospital_id)):
    e = db.query(TrainingEnrolment).filter(TrainingEnrolment.course_id == course_id,
                                           TrainingEnrolment.hospital_id == hospital_id,
                                           TrainingEnrolment.user_id == current_user["user_id"]).first()
    if not e:
        raise HTTPException(status_code=404, detail="This course has not been given to you.")
    c = _course(db, hospital_id, course_id)
    materials = _materials(db, course_id)
    done = _done_ids(db, e.enrolment_id)
    if not e.started_at:
        e.started_at = utcnow()
        db.commit()
    return {**_enrolment_out(e, len(materials), len(done & {m.material_id for m in materials})),
            "course": _course_out(c, len(materials)),
            "materials": [{**_material_out(m), "done": m.material_id in done} for m in materials]}


@router.post("/enrolments/{enrolment_id}/materials/{material_id}/done")
def mark_done(enrolment_id: str, material_id: str, db: Session = Depends(get_db),
              current_user: dict = Depends(require_permission(TAKE)), hospital_id: str = Depends(get_hospital_id)):
    e = _enrolment_for(db, hospital_id, enrolment_id, current_user)
    if e.user_id != current_user["user_id"]:
        raise HTTPException(status_code=404, detail="Training not found")
    m = _material(db, hospital_id, material_id)
    if m.course_id != e.course_id:
        raise HTTPException(status_code=404, detail="Material not found")
    if material_id not in _done_ids(db, enrolment_id):
        db.add(TrainingProgress(hospital_id=hospital_id, enrolment_id=enrolment_id, material_id=material_id))
        e.started_at = e.started_at or utcnow()
        db.commit()
    return {"done": True}


@router.post("/enrolments/{enrolment_id}/complete")
def complete_course(enrolment_id: str, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission(TAKE)),
                    hospital_id: str = Depends(get_hospital_id)):
    """Finish the course: every material must be done. Adds the Training record."""
    e = _enrolment_for(db, hospital_id, enrolment_id, current_user)
    if e.user_id != current_user["user_id"]:
        raise HTTPException(status_code=404, detail="Training not found")
    c = _course(db, hospital_id, e.course_id)
    if e.completed_at:
        return _enrolment_out(e, 0, 0)
    left = [m.title for m in _materials(db, c.course_id) if m.material_id not in _done_ids(db, enrolment_id)]
    if left:
        raise HTTPException(status_code=422, detail=f"Finish every part first. Still to do: {', '.join(left[:5])}"
                                                    + ("…" if len(left) > 5 else ""))
    hospital = db.query(Hospital).filter(Hospital.hospital_id == hospital_id).first()
    issued = date.fromisoformat(today())
    cred = StaffCredential(
        credential_id=new_id("CRD"), hospital_id=hospital_id, user_id=e.user_id, staff_name=e.staff_name,
        kind="Training", name=c.title, issuer=hospital.name if hospital else None, issued_on=issued.isoformat(),
        expires_on=add_months(issued, c.validity_months).isoformat() if c.validity_months else None,
        notes="Completed in Welbody", course_id=c.course_id)
    db.add(cred)
    e.completed_at = utcnow()
    e.credential_id = cred.credential_id
    db.commit()
    AuditService.log_for_user(db, current_user, "TRAINING_COMPLETED", "/training", "POST", f"{c.course_id} {e.enrolment_id}")
    return _enrolment_out(e, 0, 0)
