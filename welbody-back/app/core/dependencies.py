from typing import Optional
from fastapi import Depends, Header, HTTPException, status
from app.core.security import normalize_role
from app.db.session import get_db
from app.utils.auth_utils import decode_token

def get_current_user(
    authorization: Optional[str] = Header(None),
) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header. Use: Bearer <jwt>",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = authorization.split(" ", 1)[1]
    payload = decode_token(token)
    payload["role"] = normalize_role(payload.get("role"))
    return payload

def get_hospital_id(current_user: dict = Depends(get_current_user)) -> str:
    hid = current_user.get("hospital_id")
    if not hid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No hospital context in token. Please log in again.",
        )
    return hid

def require_roles(*roles: str):
    allowed_roles = {normalize_role(role) for role in roles}

    def _role_checker(current_user: dict = Depends(get_current_user)) -> dict:
        current_role = normalize_role(current_user.get("role"))
        if current_role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return current_user

    return _role_checker

def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    current_role = normalize_role(current_user.get("role"))
    if current_role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only ADMIN users can perform this action",
        )
    return current_user
