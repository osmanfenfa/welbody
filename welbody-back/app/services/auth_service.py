"""
Authentication: password login with lockout, and revocable, rotating refresh tokens.

Session model
- Access token: short-lived JWT, sent as `Authorization: Bearer`, kept in memory by the client.
- Refresh token: JWT whose id (jti) is stored in `refresh_tokens`, delivered only as an
  httpOnly cookie. Each use rotates it. Presenting a token that was already rotated or
  revoked is treated as theft and revokes every token from that login (the "family").
"""
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4

from fastapi import HTTPException, Response, status
from sqlalchemy.orm import Session, object_session

from app.core.config import settings
from app.core.logging import get_logger
from app.core.security import normalize_role, permissions_for
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.core import features
from app.services import device_service, hospital_status
from app.utils.auth_utils import (
    burn_password_check,
    decode_token,
    encode_access_token,
    encode_refresh_token,
    verify_password,
)

logger = get_logger(__name__)

_INVALID_CREDENTIALS = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
_SESSION_EXPIRED = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please log in again.")


def utcnow() -> datetime:
    """Naive UTC, matching the DateTime columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AuthService:
    # ── Login ────────────────────────────────────────────────────────────────
    @staticmethod
    def authenticate(db: Session, username: str, password: str, required_role: Optional[str] = None) -> User:
        user = db.query(User).filter(User.username == username).first()
        if not user:
            burn_password_check(password)
            raise _INVALID_CREDENTIALS

        now = utcnow()
        if user.locked_until and user.locked_until > now:
            minutes = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
            logger.warning("login blocked: account locked", extra={"user_id": user.user_id})
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed attempts. Try again in {minutes} minute(s).",
            )

        if not verify_password(password, user.hashed_password):
            AuthService.record_failure(db, user)
            raise _INVALID_CREDENTIALS

        # Checked only after the password, so these do not reveal that the account exists.
        if not user.is_active:
            raise _INVALID_CREDENTIALS
        if required_role and normalize_role(user.role) != normalize_role(required_role):
            raise _INVALID_CREDENTIALS

        if user.failed_login_attempts or user.locked_until:
            user.failed_login_attempts = 0
            user.locked_until = None
            db.commit()
        return user

    @staticmethod
    def check_not_locked(user: User) -> None:
        now = utcnow()
        if user.locked_until and user.locked_until > now:
            minutes = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed attempts. Try again in {minutes} minute(s).",
            )

    @staticmethod
    def record_failure(db: Session, user: User) -> None:
        """A wrong password or two-step code: counts towards the account lockout."""
        user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
        if user.failed_login_attempts >= settings.MAX_FAILED_LOGINS:
            user.locked_until = utcnow() + timedelta(minutes=settings.LOCKOUT_MINUTES)
            user.failed_login_attempts = 0
            logger.warning("account locked after repeated failures", extra={"user_id": user.user_id})
        db.commit()

    # ── Tokens ───────────────────────────────────────────────────────────────
    @staticmethod
    def _issue_refresh(db: Session, user_id: str, family_id: Optional[str] = None) -> tuple[str, RefreshToken]:
        record = RefreshToken(
            jti=uuid4().hex,
            family_id=family_id or uuid4().hex,
            user_id=user_id,
            expires_at=utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            created_at=utcnow(),
        )
        db.add(record)
        token = encode_refresh_token(
            user_id, record.jti, record.family_id, record.expires_at.replace(tzinfo=timezone.utc)
        )
        return token, record

    @staticmethod
    def start_session(db: Session, user: User, response: Response) -> dict:
        refresh, _ = AuthService._issue_refresh(db, user.user_id)
        db.commit()
        AuthService.set_refresh_cookie(response, refresh)
        return AuthService.auth_payload(user)

    @staticmethod
    def rotate(db: Session, refresh_token: Optional[str], response: Response) -> dict:
        if not refresh_token:
            raise _SESSION_EXPIRED
        try:
            claims = decode_token(refresh_token, "refresh")
        except HTTPException:
            raise _SESSION_EXPIRED from None

        record = db.query(RefreshToken).filter(RefreshToken.jti == claims["jti"]).with_for_update().first()
        if not record:
            raise _SESSION_EXPIRED
        if record.revoked_at is not None:
            # A rotated token came back: someone else holds a copy. End the whole login.
            AuthService.revoke_family(db, record.family_id)
            db.commit()
            logger.warning("refresh token reuse detected", extra={"user_id": record.user_id})
            raise _SESSION_EXPIRED
        if record.expires_at <= utcnow():
            raise _SESSION_EXPIRED
        # Idle timeout: an active browser renews its session at least every
        # ACCESS_TOKEN_EXPIRE_MINUTES, so an older token means nobody used it for longer
        # than IDLE_TIMEOUT_MINUTES.
        idle_limit = timedelta(minutes=settings.IDLE_TIMEOUT_MINUTES + settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        if record.created_at and record.created_at <= utcnow() - idle_limit:
            AuthService.revoke_family(db, record.family_id)
            db.commit()
            raise _SESSION_EXPIRED

        user = db.query(User).filter(User.user_id == record.user_id).first()
        if not user or not user.is_active or not hospital_status.is_open(db, user):
            AuthService.revoke_family(db, record.family_id)
            db.commit()
            raise _SESSION_EXPIRED

        new_token, new_record = AuthService._issue_refresh(db, user.user_id, record.family_id)
        record.revoked_at = utcnow()
        record.replaced_by = new_record.jti
        db.commit()
        AuthService.set_refresh_cookie(response, new_token)
        return AuthService.auth_payload(user)

    @staticmethod
    def logout(db: Session, refresh_token: Optional[str], response: Response) -> None:
        if refresh_token:
            try:
                claims = decode_token(refresh_token, "refresh")
                record = db.query(RefreshToken).filter(RefreshToken.jti == claims["jti"]).first()
                if record:
                    AuthService.revoke_family(db, record.family_id)
                    db.commit()
            except HTTPException:
                pass  # An invalid cookie is simply cleared.
        AuthService.clear_refresh_cookie(response)

    @staticmethod
    def revoke_family(db: Session, family_id: str) -> None:
        db.query(RefreshToken).filter(
            RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None)
        ).update({RefreshToken.revoked_at: utcnow()}, synchronize_session=False)

    @staticmethod
    def revoke_all_for_user(db: Session, user_id: str) -> None:
        """Call when a password, role or active flag changes: ends every session of that user
        and makes every browser ask for the password again before ID-card sign-in."""
        db.query(RefreshToken).filter(
            RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
        ).update({RefreshToken.revoked_at: utcnow()}, synchronize_session=False)
        device_service.revoke_for_user(db, user_id)

    # ── Response helpers ─────────────────────────────────────────────────────
    @staticmethod
    def auth_payload(user: User) -> dict:
        role = normalize_role(user.role)
        hospital = hospital_status.of(object_session(user), user)
        return {
            "access_token": encode_access_token(user.user_id, role, username=user.username, hospital_id=user.hospital_id),
            "token_type": "bearer",
            "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "user_id": user.user_id,
            "username": user.username,
            "role": role,
            "hospital_id": user.hospital_id,
            "hospital_name": hospital.name if hospital else None,
            "disabled_features": features.parse(hospital.disabled_features) if hospital else [],
            "permissions": permissions_for(role),
            "idle_timeout_minutes": settings.IDLE_TIMEOUT_MINUTES,
            "mfa_enabled": bool(user.mfa_enabled_at),
        }

    @staticmethod
    def set_refresh_cookie(response: Response, token: str) -> None:
        response.set_cookie(
            key=settings.REFRESH_COOKIE_NAME,
            value=token,
            max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
            path=settings.REFRESH_COOKIE_PATH,
            httponly=True,
            secure=settings.COOKIE_SECURE,
            samesite=settings.COOKIE_SAMESITE,
        )

    @staticmethod
    def clear_refresh_cookie(response: Response) -> None:
        response.delete_cookie(
            key=settings.REFRESH_COOKIE_NAME,
            path=settings.REFRESH_COOKIE_PATH,
            httponly=True,
            secure=settings.COOKIE_SECURE,
            samesite=settings.COOKIE_SAMESITE,
        )
