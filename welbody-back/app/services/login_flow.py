"""The steps every password sign-in shares (/auth/login, /admin/login, /admin/signup):
check the password, report failures to monitoring, then either start the session or ask
for the two-step code (app/services/mfa_service.py)."""
from typing import Optional

from fastapi import HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.rate_limit import client_ip
from app.core.security import SUPER_ADMIN, normalize_role
from app.models.user import User
from app.services import device_service, hospital_status, mfa_service, monitor_service
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService


def check_password(db: Session, request: Request, username: str, password: str,
                   required_role: Optional[str] = None) -> User:
    try:
        user = AuthService.authenticate(db, username, password, required_role=required_role)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            known = db.query(User.hospital_id).filter(User.username == username).first()
            monitor_service.failed_login(known[0] if known else None, client_ip(request), username)
        raise
    hospital_status.ensure_open(db, user)
    return user


def finish(db: Session, request: Request, response: Response, user: User, event_type: str, endpoint: str,
           details: Optional[str] = None) -> dict:
    """Start the session, or answer 428 asking for the two-step code."""
    if mfa_service.required_for(user):
        db.commit()
        raise mfa_service.challenge(user)
    return start(db, request, response, user, event_type, endpoint, details)


def start(db: Session, request: Request, response: Response, user: User, event_type: str, endpoint: str,
          details: Optional[str] = None) -> dict:
    if normalize_role(user.role) not in ("ADMIN", SUPER_ADMIN):  # admins cannot use ID cards
        device_service.trust(db, request, response, user)
    body = AuthService.start_session(db, user, response)
    AuditService.log_event(
        db=db, event_type=event_type, hospital_id=user.hospital_id, user_id=user.user_id,
        username=user.username, endpoint=endpoint, method="POST", ip_address=client_ip(request), details=details,
    )
    return body


def failed_code(db: Session, request: Request, user: User) -> None:
    AuthService.record_failure(db, user)
    monitor_service.failed_login(user.hospital_id, client_ip(request), user.username)
