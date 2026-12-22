"""Admin: print staff ID cards with a sign-in QR code, see who has one, revoke lost cards."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.core.security import normalize_role
from app.models.department import Department
from app.models.hospital import Hospital
from app.models.staff_badge import StaffBadge
from app.models.staff_photo import StaffPhoto
from app.models.user import User
from app.services import badge_service
from app.services.audit_service import AuditService
from app.utils.pdf_generator import generate_staff_id_cards_pdf

router = APIRouter(prefix="/admin/badges", tags=["admin"])


class CardPrintRequest(BaseModel):
    user_ids: List[str] = Field(min_length=1, max_length=500)
    # Where the app is served, e.g. https://welbody.example.org; the QR opens <login_url>/badge-login.
    login_url: str = Field(min_length=8, max_length=200)

    @field_validator("login_url")
    @classmethod
    def http_url(cls, v: str) -> str:
        v = v.strip().rstrip("/")
        if not v.startswith(("http://", "https://")) or any(ch in v for ch in "#?\"' <>"):
            raise ValueError("login_url must be the app's address, e.g. https://welbody.example.org")
        return v


@router.get("")
def list_badges(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.badge.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    staff = db.query(User).filter(User.hospital_id == hospital_id).order_by(User.full_name, User.username).all()
    active = {
        b.user_id: b for b in db.query(StaffBadge).filter(
            StaffBadge.hospital_id == hospital_id, StaffBadge.revoked_at.is_(None))
    }
    departments = {d.department_id: d.name for d in db.query(Department).filter(Department.hospital_id == hospital_id)}
    rows = []
    for u in staff:
        badge = active.get(u.user_id)
        rows.append({
            "user_id": u.user_id,
            "name": u.full_name or u.username,
            "username": u.username,
            "role": normalize_role(u.role),
            "department_name": departments.get(u.department_id),
            "is_active": u.is_active,
            "phone": u.phone,
            "address": u.address,
            "has_photo": u.photo_updated_at is not None,
            "can_have_badge": normalize_role(u.role) != "ADMIN",
            "badge": {"badge_id": badge.badge_id, "issued_at": badge.issued_at, "last_used_at": badge.last_used_at}
            if badge else None,
        })
    return {"staff": rows}


@router.post("/cards")
def print_cards(
    payload: CardPrintRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.badge.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    """Issue a fresh badge for each selected staff member and return their cards as a PDF.
    Any card printed earlier for these people stops working."""
    ids = list(dict.fromkeys(payload.user_ids))
    users = db.query(User).filter(User.hospital_id == hospital_id, User.user_id.in_(ids)).all()
    found = {u.user_id: u for u in users}
    missing = [i for i in ids if i not in found]
    if missing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown staff: {', '.join(missing[:5])}")
    blocked = [u for u in users if normalize_role(u.role) == "ADMIN" or not u.is_active]
    if blocked:
        names = ", ".join((u.full_name or u.username) for u in blocked[:5])
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Cards are only for active, non-admin staff: {names}")

    departments = {d.department_id: d.name for d in db.query(Department).filter(Department.hospital_id == hospital_id)}
    hospital = db.query(Hospital).filter(Hospital.hospital_id == hospital_id).first()
    photos = {
        p.user_id: p.content for p in db.query(StaffPhoto).filter(
            StaffPhoto.hospital_id == hospital_id, StaffPhoto.user_id.in_(ids))
    }
    cards = []
    for user_id in ids:
        user = found[user_id]
        badge, secret = badge_service.issue(db, user, issued_by=current_user["user_id"])
        cards.append({
            "name": user.full_name or user.username,
            "role": normalize_role(user.role),
            "department": departments.get(user.department_id),
            "user_id": user.user_id,
            "issued_at": badge.issued_at,
            "phone": user.phone,
            "address": user.address,
            "photo": photos.get(user.user_id),
            "qr_value": f"{payload.login_url}/badge-login#{secret}",
        })
    db.commit()  # badges become valid only once the PDF holding their secrets is built below

    pdf = generate_staff_id_cards_pdf(hospital.name if hospital else "Hospital", cards)
    AuditService.log_for_user(db, current_user, "STAFF_BADGES_ISSUED", "/admin/badges/cards", "POST",
                              f"Issued {len(cards)} ID card(s): {', '.join(ids[:20])}")
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="staff-id-cards.pdf"'})


@router.post("/{user_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
def revoke_badge(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.badge.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    user = db.query(User).filter(User.user_id == user_id, User.hospital_id == hospital_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    revoked = badge_service.revoke_active(db, user_id)
    db.commit()
    AuditService.log_for_user(db, current_user, "STAFF_BADGE_REVOKED", f"/admin/badges/{user_id}/revoke", "POST",
                              f"Revoked {revoked} badge(s) of {user_id}")
    return None
