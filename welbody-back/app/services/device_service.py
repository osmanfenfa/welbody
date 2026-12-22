"""
Trusted devices for ID-card sign-in.

An ID card alone is a bearer credential. To stop a lost or copied card working on
any browser, card sign-in without a password is accepted only on a browser where
that same person has signed in with their password within TRUSTED_DEVICE_DAYS.
On a new browser the card asks for the password once, which then trusts it.

The browser keeps a random 256-bit secret in an httpOnly cookie (path /auth, so it
goes only to sign-in endpoints); the database stores its SHA-256. One browser can be
trusted for several people, e.g. a shared ward tablet.

Trust is withdrawn when the person's password, role or active status changes
(AuthService.revoke_all_for_user). A revoked or reprinted card stops working on every
browser anyway, because the card itself is checked first.
"""
import hashlib
from secrets import token_urlsafe
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Request, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.trusted_device import TrustedDevice
from app.models.user import User



def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _cookie_secret(request: Request) -> Optional[str]:
    value = request.cookies.get(settings.DEVICE_COOKIE_NAME)
    if value and 40 <= len(value) <= 64 and all(c.isalnum() or c in "-_" for c in value):
        return value
    return None


def is_trusted(db: Session, request: Request, user: User) -> bool:
    secret = _cookie_secret(request)
    if not secret:
        return False
    cutoff = _utcnow() - timedelta(days=settings.TRUSTED_DEVICE_DAYS)
    record = db.query(TrustedDevice).filter(
        TrustedDevice.device_hash == _hash(secret),
        TrustedDevice.user_id == user.user_id,
        TrustedDevice.revoked_at.is_(None),
        TrustedDevice.trusted_at > cutoff,
    ).first()
    if record:
        record.last_used_at = _utcnow()
    return record is not None


def trust(db: Session, request: Request, response: Response, user: User) -> None:
    """Call after a successful password check: trust this browser for this person."""
    secret = _cookie_secret(request) or token_urlsafe(32)
    device_hash = _hash(secret)
    now = _utcnow()
    record = db.query(TrustedDevice).filter(
        TrustedDevice.device_hash == device_hash, TrustedDevice.user_id == user.user_id
    ).first()
    if record is None:
        record = TrustedDevice(device_hash=device_hash, user_id=user.user_id, hospital_id=user.hospital_id)
        db.add(record)
    record.trusted_at = now          # the trust period restarts at every password sign-in
    record.last_used_at = now
    record.revoked_at = None
    record.user_agent = (request.headers.get("user-agent") or "")[:200] or None
    db.commit()
    response.set_cookie(
        key=settings.DEVICE_COOKIE_NAME,
        value=secret,
        max_age=settings.TRUSTED_DEVICE_DAYS * 24 * 3600,
        path=settings.REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
    )


def revoke_for_user(db: Session, user_id: str) -> int:
    """Every browser must ask this person for their password again. Caller commits."""
    return db.query(TrustedDevice).filter(
        TrustedDevice.user_id == user_id, TrustedDevice.revoked_at.is_(None)
    ).update({TrustedDevice.revoked_at: _utcnow()}, synchronize_session=False)
