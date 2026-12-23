"""Complaints and suggestions: any staff member sends one; the hospital admin reviews and responds."""
from datetime import datetime
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.models.feedback import Feedback
from app.models.user import User
from app.services.audit_service import AuditService

router = APIRouter(prefix="/feedback", tags=["feedback"])

Category = Literal["complaint", "suggestion"]
Status = Literal["open", "in_review", "resolved", "dismissed"]


class FeedbackCreate(BaseModel):
    category: Category
    subject: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=5, max_length=5000)
    is_anonymous: bool = False


class FeedbackRespond(BaseModel):
    status: Optional[Status] = None
    admin_response: Optional[str] = Field(None, max_length=5000)


def _serialize(f: Feedback, for_admin: bool) -> dict:
    hide_author = for_admin and f.is_anonymous
    return {
        "feedback_id": f.feedback_id,
        "category": f.category,
        "subject": f.subject,
        "message": f.message,
        "is_anonymous": f.is_anonymous,
        "submitted_by_name": None if hide_author else f.submitted_by_name,
        "submitted_by_role": None if hide_author else f.submitted_by_role,
        "status": f.status,
        "admin_response": f.admin_response,
        "responded_by": f.responded_by,
        "responded_at": f.responded_at,
        "created_at": f.created_at,
        "updated_at": f.updated_at,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def submit_feedback(
    payload: FeedbackCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("feedback.create")),
    hospital_id: str = Depends(get_hospital_id),
):
    user = db.query(User).filter(User.user_id == current_user["user_id"]).first()
    item = Feedback(
        feedback_id=f"FBK-{datetime.utcnow():%Y%m%d}-{uuid4().hex[:6].upper()}",
        hospital_id=hospital_id,
        user_id=current_user["user_id"],
        submitted_by_name=(user.full_name or user.username) if user else current_user.get("username"),
        submitted_by_role=current_user.get("role"),
        is_anonymous=payload.is_anonymous,
        category=payload.category,
        subject=payload.subject.strip(),
        message=payload.message.strip(),
        status="open",
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _serialize(item, for_admin=False)


@router.get("/mine")
def my_feedback(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("feedback.create")),
    hospital_id: str = Depends(get_hospital_id),
):
    items = (
        db.query(Feedback)
        .filter(Feedback.hospital_id == hospital_id, Feedback.user_id == current_user["user_id"])
        .order_by(Feedback.created_at.desc(), Feedback.id.desc())
        .all()
    )
    return {"total": len(items), "feedback": [_serialize(f, for_admin=False) for f in items]}


@router.get("")
def list_feedback(
    category: Optional[Category] = None,
    status_filter: Optional[Status] = Query(None, alias="status"),
    skip: int = 0,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.feedback.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    query = db.query(Feedback).filter(Feedback.hospital_id == hospital_id)
    if category:
        query = query.filter(Feedback.category == category)
    if status_filter:
        query = query.filter(Feedback.status == status_filter)
    total = query.count()
    counts = {s: db.query(Feedback).filter(Feedback.hospital_id == hospital_id, Feedback.status == s).count()
              for s in ("open", "in_review", "resolved", "dismissed")}
    items = query.order_by(Feedback.created_at.desc(), Feedback.id.desc()).offset(skip).limit(limit).all()
    return {"total": total, "counts": counts, "feedback": [_serialize(f, for_admin=True) for f in items]}


@router.patch("/{feedback_id}")
def respond_to_feedback(
    feedback_id: str,
    payload: FeedbackRespond,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.feedback.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    item = db.query(Feedback).filter(Feedback.feedback_id == feedback_id, Feedback.hospital_id == hospital_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Feedback not found")
    if payload.status is None and payload.admin_response is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Give a status or a response")
    if payload.status is not None:
        item.status = payload.status
    if payload.admin_response is not None:
        admin = db.query(User).filter(User.user_id == current_user["user_id"]).first()
        item.admin_response = payload.admin_response.strip() or None
        item.responded_by = (admin.full_name or admin.username) if admin else current_user.get("username")
        item.responded_at = datetime.utcnow()
        if payload.status is None and item.status == "open":
            item.status = "in_review"
    db.commit()
    db.refresh(item)
    AuditService.log_for_user(db, current_user, "FEEDBACK_UPDATED", f"/feedback/{feedback_id}", "PATCH",
                              f"{feedback_id} status={item.status}")
    return _serialize(item, for_admin=True)
