"""
The Super Admin (the people who run Welbody): see every hospital, approve or reject sign-ups,
suspend, deactivate and reactivate, correct details, and switch features on or off.

No patient data here, and none reachable: these requests run with the "platform" setting
(app/db/tenant.py), and the database shows it only hospitals, accounts and its own log.
Every change is written to the audit log of the hospital concerned, so its admin sees it too.
"""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core import features
from app.core.dependencies import get_db, require_permission
from app.core.security import normalize_role
from app.models.audit import AuditLog
from app.models.hospital import Hospital
from app.models.user import User
from app.services import hospital_status
from app.services.audit_service import AuditService
from app.services.auth_service import utcnow

router = APIRouter(prefix="/platform", tags=["super admin"])
READ, MANAGE = "platform.hospital.read", "platform.hospital.manage"
SIGN_INS = ("LOGIN", "ADMIN_LOGIN", "BADGE_LOGIN")


class HospitalEdit(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    address: Optional[str] = Field(default=None, max_length=500)
    phone: Optional[str] = Field(default=None, max_length=50)
    email: Optional[EmailStr] = None

    @field_validator("name", "address", "phone", "email", mode="before")
    @classmethod
    def _tidy(cls, v, info):
        v = v.strip() if isinstance(v, str) else v
        return v if v or info.field_name == "name" else None


class StatusChange(BaseModel):
    action: Literal["approve", "reject", "suspend", "deactivate", "reactivate"]
    # Shown to the hospital's staff when they try to sign in.
    reason: Optional[str] = Field(default=None, max_length=500)


class FeatureChange(BaseModel):
    disabled: list[str] = Field(max_length=50)


def _hospital(db: Session, hospital_id: str, lock: bool = False) -> Hospital:
    q = db.query(Hospital).filter(Hospital.hospital_id == hospital_id)
    h = (q.with_for_update() if lock else q).first()
    if not h:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")
    return h


def _json(h: Hospital) -> dict:
    return {
        "hospital_id": h.hospital_id, "name": h.name, "address": h.address, "phone": h.phone, "email": h.email,
        "status": h.status, "status_reason": h.status_reason, "status_changed_at": h.status_changed_at,
        "status_changed_by": h.status_changed_by, "disabled_features": features.parse(h.disabled_features),
        "created_at": h.created_at,
        "actions": [a for a, (allowed, _, _) in hospital_status.ACTIONS.items() if h.status in allowed],
    }


def _log(db: Session, request: Request, user: dict, h: Hospital, event: str, details: str) -> None:
    AuditService.log_event(
        db=db, event_type=event, hospital_id=h.hospital_id, user_id=user["user_id"], username=user["username"],
        endpoint=request.url.path[:255], method=request.method, details=details,
        ip_address=request.client.host if request.client else None)


def _last_sign_ins(db: Session, ids: list[str]) -> dict:
    return dict(db.query(AuditLog.hospital_id, func.max(AuditLog.created_at))
                .filter(AuditLog.hospital_id.in_(ids), AuditLog.event_type.in_(SIGN_INS))
                .group_by(AuditLog.hospital_id).all()) if ids else {}


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: dict = Depends(require_permission(READ))):
    by_status = dict(db.query(Hospital.status, func.count(Hospital.id)).group_by(Hospital.status).all())
    return {
        "total": sum(by_status.values()),
        "by_status": {s: by_status.get(s, 0) for s in hospital_status.STATUSES},
        "accounts": db.query(func.count(User.id)).filter(User.hospital_id.isnot(None), User.is_active.is_(True)).scalar(),
    }


@router.get("/features")
def list_features(_: dict = Depends(require_permission(READ))):
    return {"features": [{"key": f.key, "name": f.name, "description": f.description} for f in features.FEATURES]}


@router.get("/hospitals")
def list_hospitals(
    state: Optional[Literal["pending", "active", "rejected", "suspended", "deactivated"]] = Query(None, alias="status"),
    search: Optional[str] = Query(None, max_length=100),
    skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db), _: dict = Depends(require_permission(READ)),
):
    q = db.query(Hospital)
    if state:
        q = q.filter(Hospital.status == state)
    if search and search.strip():
        term = search.strip()
        q = q.filter(or_(*(c.icontains(term, autoescape=True) for c in
                           (Hospital.name, Hospital.hospital_id, Hospital.email, Hospital.phone, Hospital.address))))
    total = q.count()
    rows = q.order_by(Hospital.created_at.desc(), Hospital.id.desc()).offset(skip).limit(limit).all()
    ids = [h.hospital_id for h in rows]
    staff = dict(db.query(User.hospital_id, func.count(User.id))
                 .filter(User.hospital_id.in_(ids), User.is_active.is_(True)).group_by(User.hospital_id).all()) if ids else {}
    seen = _last_sign_ins(db, ids)
    return {"total": total, "hospitals": [
        {**_json(h), "accounts": staff.get(h.hospital_id, 0), "last_sign_in": seen.get(h.hospital_id)} for h in rows]}


@router.get("/hospitals/{hospital_id}")
def get_hospital(hospital_id: str, db: Session = Depends(get_db), _: dict = Depends(require_permission(READ))):
    h = _hospital(db, hospital_id)
    roles: dict[str, int] = {}
    for role, n in (db.query(User.role, func.count(User.id))
                    .filter(User.hospital_id == hospital_id, User.is_active.is_(True)).group_by(User.role).all()):
        roles[normalize_role(role)] = roles.get(normalize_role(role), 0) + n
    admins = [{"user_id": u.user_id, "username": u.username, "full_name": u.full_name, "email": u.email,
               "phone": u.phone, "is_active": u.is_active, "two_step": bool(u.mfa_enabled_at)}
              for u in db.query(User).filter(User.hospital_id == hospital_id, User.role == "ADMIN").order_by(User.id)]
    history = (db.query(AuditLog).filter(AuditLog.hospital_id == hospital_id, AuditLog.event_type.startswith("PLATFORM_", autoescape=True))
               .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(50).all())
    return {**_json(h), "accounts": sum(roles.values()), "accounts_by_role": roles, "admins": admins,
            "last_sign_in": _last_sign_ins(db, [hospital_id]).get(hospital_id),
            "history": [_entry(a) for a in history]}


def _entry(a: AuditLog) -> dict:
    return {"id": a.id, "event_type": a.event_type, "hospital_id": a.hospital_id, "username": a.username,
            "details": a.details, "created_at": a.created_at}


@router.put("/hospitals/{hospital_id}")
def edit_hospital(hospital_id: str, payload: HospitalEdit, request: Request, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE))):
    h = _hospital(db, hospital_id, lock=True)
    changed = []
    for field in ("name", "address", "phone", "email"):
        new, old = getattr(payload, field), getattr(h, field)
        if (new or None) != (old or None):
            changed.append(f"{field}: {old or 'empty'} -> {new or 'empty'}")
            setattr(h, field, new)
    if changed:
        db.commit()
        _log(db, request, current_user, h, "PLATFORM_HOSPITAL_EDITED", "; ".join(changed))
    return _json(h)


@router.post("/hospitals/{hospital_id}/status")
def change_status(hospital_id: str, payload: StatusChange, request: Request, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(MANAGE))):
    """Takes effect at once: every request of a hospital that is not active is refused."""
    allowed, becomes, needs_reason = hospital_status.ACTIONS[payload.action]
    reason = (payload.reason or "").strip() or None
    if needs_reason and not reason:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Give a reason. The hospital's staff will see it.")
    h = _hospital(db, hospital_id, lock=True)
    if h.status not in allowed:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"This hospital is {h.status}, so that is not possible.")
    before, h.status = h.status, becomes
    h.is_active = becomes == hospital_status.ACTIVE
    h.status_reason, h.status_changed_at, h.status_changed_by = reason, utcnow(), current_user["username"]
    db.commit()
    _log(db, request, current_user, h, f"PLATFORM_HOSPITAL_{becomes.upper()}",
         f"{h.name}: {before} -> {becomes}" + (f". Reason: {reason}" if reason else ""))
    return _json(h)


@router.put("/hospitals/{hospital_id}/features")
def change_features(hospital_id: str, payload: FeatureChange, request: Request, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission(MANAGE))):
    unknown = sorted(set(payload.disabled) - set(features.BY_KEY))
    if unknown:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Unknown feature: {', '.join(unknown)}")
    h = _hospital(db, hospital_id, lock=True)
    before, after = set(features.parse(h.disabled_features)), set(payload.disabled)
    if before != after:
        h.disabled_features = features.store(after)
        db.commit()
        names = lambda keys: ", ".join(f.name for f in features.FEATURES if f.key in keys)  # noqa: E731
        parts = [f"Switched off: {names(after - before)}"] if after - before else []
        parts += [f"Switched on: {names(before - after)}"] if before - after else []
        _log(db, request, current_user, h, "PLATFORM_FEATURES_CHANGED", "; ".join(parts))
    return _json(h)


@router.get("/activity")
def activity(skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
             db: Session = Depends(get_db), _: dict = Depends(require_permission(READ))):
    """Everything Super Admins did, newest first. The log cannot be edited (migration 0006)."""
    q = (db.query(AuditLog, Hospital.name).outerjoin(Hospital, Hospital.hospital_id == AuditLog.hospital_id)
         .filter(AuditLog.event_type.startswith("PLATFORM_", autoescape=True)))
    rows = q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).offset(skip).limit(limit).all()
    return {"total": q.count(), "activity": [{**_entry(a), "hospital_name": name} for a, name in rows]}
