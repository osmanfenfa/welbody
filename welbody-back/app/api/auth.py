from typing import Optional

from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_current_user, get_db
from app.core.security import permissions_for
from app.db.tenant import system_access
from app.schemas.admin import AuthResponse
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


def _client_ip(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Authenticate any staff member. Sets the refresh cookie and returns an access token."""
    # Runs before the hospital is known: the username lookup must see every hospital.
    with system_access(db):
        user = AuthService.authenticate(db, payload.username, payload.password)
        body = AuthService.start_session(db, user, response)
        AuditService.log_event(
            db=db, event_type="LOGIN", hospital_id=user.hospital_id,
            user_id=user.user_id, username=user.username,
            endpoint="/auth/login", method="POST", ip_address=_client_ip(request),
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
