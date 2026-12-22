"""
Staff ID-card badges.

The QR code on a card holds a URL like  https://<app>/badge-login#<secret>.
The secret is 256 random bits; the database keeps only its SHA-256, so a database
leak does not yield working badges. The secret sits after '#', which browsers never
send to a server, so it does not end up in web-server or proxy logs.

A badge is a bearer credential, like a door access card: whoever holds the card can
sign in as its owner. That is why:
- issuing a new card revokes the owner's previous card, and an admin can revoke one;
- deactivating or deleting the account stops its badge working at once;
- ADMIN accounts cannot sign in with a badge (password only);
- every badge sign-in is written to the audit log.
"""
import hashlib
import secrets
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.staff_badge import StaffBadge
from app.models.user import User


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def revoke_active(db: Session, user_id: str) -> int:
    now = _utcnow()
    badges = db.query(StaffBadge).filter(StaffBadge.user_id == user_id, StaffBadge.revoked_at.is_(None)).all()
    for badge in badges:
        badge.revoked_at = now
    return len(badges)


def issue(db: Session, user: User, issued_by: str) -> tuple[StaffBadge, str]:
    """Revoke the user's current badge and create a new one. Returns (badge, secret). Caller commits."""
    revoke_active(db, user.user_id)
    secret = secrets.token_urlsafe(32)
    badge = StaffBadge(
        badge_id=f"BDG-{uuid4().hex[:10].upper()}",
        user_id=user.user_id,
        hospital_id=user.hospital_id,
        token_hash=hash_secret(secret),
        issued_by=issued_by,
        issued_at=_utcnow(),
    )
    db.add(badge)
    return badge, secret


def find_active(db: Session, secret: str) -> Optional[StaffBadge]:
    if not secret or len(secret) > 200:
        return None
    return (
        db.query(StaffBadge)
        .filter(StaffBadge.token_hash == hash_secret(secret), StaffBadge.revoked_at.is_(None))
        .first()
    )


def extract_secret(scanned: str) -> str:
    """Accept the bare secret or the whole scanned URL (handheld scanners type the full URL)."""
    value = (scanned or "").strip()
    if "#" in value:
        value = value.rsplit("#", 1)[1]
    return value.strip()
