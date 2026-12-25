from typing import Optional

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core import rate_limit
from app.core.config import settings
from app.core.dependencies import get_current_user, get_db
from app.core.logging import get_logger
from app.core import features
from app.core.security import SUPER_ADMIN, normalize_role, permissions_for
from app.db.tenant import system_access
from app.schemas.admin import AuthResponse
from app.services.audit_service import AuditService
from app.services import badge_service, device_service, hospital_status, login_flow, mfa_service, monitor_service
from app.services.auth_service import AuthService, utcnow
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["auth"])
logger = get_logger(__name__)


class LoginRequest(BaseModel):
    username: str
    password: str


class BadgeLoginRequest(BaseModel):
    # The secret from the ID card's QR code, or the whole scanned URL.
    token: str = Field(min_length=10, max_length=400)
    # Needed only on a browser this person has not signed in on with their password.
    password: Optional[str] = Field(default=None, max_length=128)


class MfaTokenRequest(BaseModel):
    mfa_token: str = Field(min_length=20, max_length=2000)


class MfaCodeRequest(MfaTokenRequest):
    # A 6-digit code from the app, or a recovery code (xxxx-xxxx-xxxx).
    code: str = Field(min_length=6, max_length=20)


def _client_ip(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


@router.post("/login", response_model=AuthResponse, dependencies=[Depends(rate_limit.sign_in)])
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Authenticate any staff member. Sets the refresh cookie and returns an access token.
    Accounts with two-step sign-in (all admins) get 428 mfa_required / mfa_setup_required."""
    # Runs before the hospital is known: the username lookup must see every hospital.
    with system_access(db):
        user = login_flow.check_password(db, request, payload.username, payload.password)
        return login_flow.finish(db, request, response, user, "LOGIN", "/auth/login")


# ── Two-step sign-in ───────────────────────────────────────────────────────
@router.post("/mfa/setup", dependencies=[Depends(rate_limit.sign_in)])
def mfa_setup(payload: MfaTokenRequest, db: Session = Depends(get_db)):
    """After the password: a new authenticator secret, as a QR code to scan."""
    with system_access(db):
        user = mfa_service.user_from_token(db, payload.mfa_token)
        AuthService.check_not_locked(user)
        return mfa_service.start_setup(db, user)


@router.post("/mfa/enable", response_model=AuthResponse, dependencies=[Depends(rate_limit.sign_in)])
def mfa_enable(payload: MfaCodeRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Confirm the first code: turns two-step sign-in on and signs in. The reply carries
    the recovery codes, shown once."""
    with system_access(db):
        user = mfa_service.user_from_token(db, payload.mfa_token)
        AuthService.check_not_locked(user)
        try:
            codes = mfa_service.enable(db, user, payload.code)
        except HTTPException as exc:
            if exc.status_code == status.HTTP_401_UNAUTHORIZED:
                login_flow.failed_code(db, request, user)
            raise
        AuditService.log_event(db=db, event_type="MFA_ENABLED", hospital_id=user.hospital_id, user_id=user.user_id,
                               username=user.username, endpoint="/auth/mfa/enable", method="POST",
                               ip_address=_client_ip(request))
        body = login_flow.start(db, request, response, user, "LOGIN", "/auth/mfa/enable", "two-step sign-in")
        return {**body, "recovery_codes": codes}


@router.post("/mfa/verify", response_model=AuthResponse, dependencies=[Depends(rate_limit.sign_in)])
def mfa_verify(payload: MfaCodeRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """The second step: a code from the authenticator app, or a one-time recovery code."""
    with system_access(db):
        user = mfa_service.user_from_token(db, payload.mfa_token)
        AuthService.check_not_locked(user)
        try:
            how = mfa_service.verify(db, user, payload.code)
        except HTTPException as exc:
            if exc.status_code == status.HTTP_401_UNAUTHORIZED:
                login_flow.failed_code(db, request, user)
            raise
        details = "two-step sign-in"
        if how == "recovery_code":
            left = mfa_service.recovery_codes_left(user)
            details = f"two-step sign-in with a recovery code ({left} left)"
            monitor_service.raise_alert(user.hospital_id, "mfa_recovery_code", "warning",
                                        f"{user.username} signed in with a recovery code ({left} left).",
                                        {"username": user.username, "ip": _client_ip(request)})
        return login_flow.start(db, request, response, user, "LOGIN", "/auth/mfa/verify", details)


@router.get("/mfa/status")
def mfa_status(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.user_id == current_user["user_id"]).first()
    return {
        "enabled": mfa_service.is_enabled(user),
        "required": mfa_service.required_for(user),
        "recovery_codes_left": mfa_service.recovery_codes_left(user) if mfa_service.is_enabled(user) else 0,
    }


@router.post("/badge-login", response_model=AuthResponse, dependencies=[Depends(rate_limit.sign_in)])
def badge_login(payload: BadgeLoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Sign in by scanning a staff ID card (see app/services/badge_service.py).

    On a browser where this person has not signed in with their password, answers
    428 {code: password_required} until the request also carries their password
    (see app/services/device_service.py)."""
    invalid = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="This ID card is not valid. Ask your admin for a new card.")
    with system_access(db):
        badge = badge_service.find_active(db, badge_service.extract_secret(payload.token))
        user = db.query(User).filter(User.user_id == badge.user_id).first() if badge else None
        if not badge or not user or not user.is_active or normalize_role(user.role) in ("ADMIN", SUPER_ADMIN):
            logger.warning("badge sign-in rejected", extra={"ip": _client_ip(request)})
            monitor_service.failed_login(user.hospital_id if user else None, _client_ip(request))
            raise invalid
        hospital_status.ensure_open(db, user)
        if "id_cards" in features.parse(hospital_status.of(db, user).disabled_features):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                detail="ID card sign-in is switched off for your hospital. Sign in with your password.")

        # On a browser this person has not used with their password, the card alone is not enough.
        new_device = not device_service.is_trusted(db, request, user)
        if new_device:
            if not payload.password:
                db.commit()
                raise HTTPException(
                    status_code=status.HTTP_428_PRECONDITION_REQUIRED,
                    detail={
                        "code": "password_required",
                        "message": "This device is new for this ID card. Enter your password to continue.",
                        "name": user.full_name or user.username,
                    },
                )
            # Same checks as a password sign-in: lockout after repeated failures, generic error.
            login_flow.check_password(db, request, user.username, payload.password)
            device_service.trust(db, request, response, user)

        badge.last_used_at = utcnow()
        db.commit()
        body = AuthService.start_session(db, user, response)
        AuditService.log_event(
            db=db, event_type="BADGE_LOGIN", hospital_id=user.hospital_id,
            user_id=user.user_id, username=user.username,
            endpoint="/auth/badge-login", method="POST", ip_address=_client_ip(request),
            details=f"badge {badge.badge_id}" + (" on a new device (password confirmed)" if new_device else ""),
        )
    return body


@router.post("/refresh", response_model=AuthResponse)
def refresh(
    response: Response,
    db: Session = Depends(get_db),
    refresh_cookie: Optional[str] = Cookie(None, alias=settings.REFRESH_COOKIE_NAME),
):
    """Exchange the refresh cookie for a new access token (and a rotated refresh cookie)."""
    with system_access(db):
        return AuthService.rotate(db, refresh_cookie, response)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    db: Session = Depends(get_db),
    refresh_cookie: Optional[str] = Cookie(None, alias=settings.REFRESH_COOKIE_NAME),
):
    """Revoke this login's refresh tokens and clear the cookie. Safe to call when already logged out."""
    with system_access(db):
        AuthService.logout(db, refresh_cookie, response)
    return None


@router.get("/me")
def me(current_user: dict = Depends(get_current_user)):
    return {**current_user, "permissions": permissions_for(current_user["role"])}
