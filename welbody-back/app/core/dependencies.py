from typing import Optional

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core import features
from app.core.security import SUPER_ADMIN, has_permissions, normalize_role
from app.db.session import get_db
from app.db.tenant import set_platform, set_tenant, system_access
from app.models.hospital import Hospital
from app.models.user import User
from app.utils.auth_utils import decode_token

__all__ = ["get_db", "get_current_user", "get_hospital_id", "require_permission", "require_admin"]


def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> dict:
    """
    Resolve the caller from a Bearer access token.

    The user is re-read from the database on every request, so deactivating a user
    or changing their role takes effect immediately rather than when the token expires.
    The same goes for their hospital: suspended means no request works, and a feature the
    Super Admin switched off is refused here, for every endpoint at once.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    claims = decode_token(authorization.split(" ", 1)[1], "access")
    # The hospital is not known until the user is loaded; after that, RLS scopes the
    # whole request to that user's hospital.
    with system_access(db):
        found = (db.query(User, Hospital.status, Hospital.disabled_features)
                 .outerjoin(Hospital, Hospital.hospital_id == User.hospital_id)
                 .filter(User.user_id == claims["sub"]).first())
    user, hospital_state, disabled = found or (None, None, None)
    platform = bool(user) and normalize_role(user.role) == SUPER_ADMIN
    if platform and not user.hospital_id:
        set_platform(db)
    else:
        set_tenant(db, user.hospital_id if user else None)
    if (not user or not user.is_active or (platform and user.hospital_id)
            or (user.hospital_id and hospital_state != "active")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    current = {
        "user_id": user.user_id,
        "username": user.username,
        "role": normalize_role(user.role),
        "hospital_id": user.hospital_id,
    }
    request.state.user = current  # read by the audit middleware
    off = features.blocked_by(request.scope["path"], request.method, features.parse(disabled))
    if off:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail=f"{off.name} is switched off for your hospital.")
    return current


def get_hospital_id(current_user: dict = Depends(get_current_user)) -> str:
    hid = current_user.get("hospital_id")
    if not hid:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your account is not linked to a hospital")
    return hid


def require_permission(*permissions: str):
    """Allow the request only if the caller's role grants every listed permission."""

    def _checker(current_user: dict = Depends(get_current_user)) -> dict:
        if not has_permissions(current_user.get("role"), *permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return current_user

    return _checker


def require_any_permission(*permissions: str):
    """Allow the request if the caller's role grants at least one of the listed permissions.
    The handler then checks the one it needs for the specific item (e.g. a record section)."""

    def _checker(current_user: dict = Depends(get_current_user)) -> dict:
        if not any(has_permissions(current_user.get("role"), p) for p in permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return current_user

    return _checker


def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user.get("role") != "ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only ADMIN users can perform this action")
    return current_user
