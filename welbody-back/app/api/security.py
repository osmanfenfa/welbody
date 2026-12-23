"""Admin: security alerts (app/services/monitor_service.py) and review of emergency
("break-glass") access to patient records."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.models.break_glass import BreakGlassAccess
from app.models.patient import Patient
from app.models.security_alert import SecurityAlert
from app.services.audit_service import AuditService
from app.services.auth_service import utcnow

router = APIRouter(prefix="/admin", tags=["security"])


class ReviewRequest(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)


def _alert(a: SecurityAlert) -> dict:
    return {
        "id": a.id, "kind": a.kind, "severity": a.severity, "message": a.message, "details": a.details,
        "created_at": a.created_at, "acknowledged_at": a.acknowledged_at, "acknowledged_by": a.acknowledged_by,
    }


def _grant(g: BreakGlassAccess, names: dict) -> dict:
    return {
        "id": g.id, "username": g.username, "user_id": g.user_id, "patient_id": g.patient_id,
        "patient_name": names.get(g.patient_id), "reason": g.reason, "created_at": g.created_at,
        "expires_at": g.expires_at, "active": g.expires_at > utcnow(),
        "reviewed_at": g.reviewed_at, "reviewed_by": g.reviewed_by, "review_note": g.review_note,
    }


@router.get("/security-alerts")
def list_alerts(
    open_only: bool = False,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.audit.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    q = db.query(SecurityAlert).filter(SecurityAlert.hospital_id == hospital_id)
    open_count = q.filter(SecurityAlert.acknowledged_at.is_(None)).count()
    if open_only:
        q = q.filter(SecurityAlert.acknowledged_at.is_(None))
    total = q.count()
    rows = q.order_by(SecurityAlert.created_at.desc(), SecurityAlert.id.desc()).offset(skip).limit(limit).all()
    return {"total": total, "open": open_count, "alerts": [_alert(a) for a in rows]}


@router.put("/security-alerts/{alert_id}/acknowledge")
def acknowledge_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.security.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    a = db.query(SecurityAlert).filter(SecurityAlert.id == alert_id, SecurityAlert.hospital_id == hospital_id).first()
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    if not a.acknowledged_at:
        a.acknowledged_at = utcnow()
        a.acknowledged_by = current_user["username"]
        db.commit()
        AuditService.log_for_user(db, current_user, "SECURITY_ALERT_ACKNOWLEDGED",
                                  f"/admin/security-alerts/{alert_id}/acknowledge", "PUT", a.message)
    return _alert(a)


@router.get("/emergency-access")
def list_emergency_access(
    pending_only: bool = False,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.audit.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    q = db.query(BreakGlassAccess).filter(BreakGlassAccess.hospital_id == hospital_id)
    pending = q.filter(BreakGlassAccess.reviewed_at.is_(None)).count()
    if pending_only:
        q = q.filter(BreakGlassAccess.reviewed_at.is_(None))
    total = q.count()
    rows = q.order_by(BreakGlassAccess.created_at.desc(), BreakGlassAccess.id.desc()).offset(skip).limit(limit).all()
    ids = {g.patient_id for g in rows}
    names = {p.patient_id: " ".join(filter(None, [p.first_name, p.last_name]))
             for p in db.query(Patient).filter(Patient.patient_id.in_(ids))} if ids else {}
    return {"total": total, "pending": pending, "grants": [_grant(g, names) for g in rows]}


@router.put("/emergency-access/{grant_id}/review")
def review_emergency_access(
    grant_id: int,
    payload: ReviewRequest,
    end_now: bool = False,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.security.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    """Mark a grant as reviewed; end_now=true also ends it if it is still running."""
    g = db.query(BreakGlassAccess).filter(BreakGlassAccess.id == grant_id, BreakGlassAccess.hospital_id == hospital_id).first()
    if not g:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    now = utcnow()
    g.reviewed_at = now
    g.reviewed_by = current_user["username"]
    g.review_note = (payload.note or "").strip() or None
    if end_now and g.expires_at > now:
        g.expires_at = now
    db.commit()
    AuditService.log_for_user(db, current_user, "BREAK_GLASS_REVIEWED", f"/admin/emergency-access/{grant_id}/review", "PUT",
                              f"Reviewed emergency access by {g.username}" + (" (ended)" if end_now else "")
                              + (f": {g.review_note}" if g.review_note else ""), patient_id=g.patient_id)
    return _grant(g, {})
