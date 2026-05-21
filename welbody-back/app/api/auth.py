from fastapi import APIRouter, Depends, HTTPException, status, Header
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from typing import Optional
from app.core.config import settings
from app.core.security import ROLE_PERMISSIONS, normalize_role
from app.core.dependencies import get_db
from app.models.user import User
from app.utils.auth_utils import create_refresh_token, encode_token, decode_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str
    role: Optional[str] = None
    username: str
    hospital_id: Optional[str] = None
    permissions: list[str] = Field(default_factory=list)


class RefreshRequest(BaseModel):
    refresh_token: str


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate a user and return a signed JWT access token."""
    user = db.query(User).filter(User.username == payload.username).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not verify_password(payload.password, user.hashed_password or ""):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    token = encode_token(user.user_id, user.role or "", username=user.username, hospital_id=user.hospital_id)
    refresh = create_refresh_token(user.user_id)
    normalized_role = normalize_role(user.role)
    return {
        "access_token": token,
        "refresh_token": refresh,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user_id": user.user_id,
        "role": user.role,
        "username": user.username,
        "hospital_id": user.hospital_id,
        "permissions": ROLE_PERMISSIONS.get(normalized_role, []),
    }


@router.post("/refresh", response_model=LoginResponse)
def refresh_token(payload: RefreshRequest, db: Session = Depends(get_db)):
    """Exchange a refresh token for a new access token."""
    data = decode_token(payload.refresh_token)
    user = db.query(User).filter(User.user_id == data["user_id"]).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    token = encode_token(user.user_id, user.role or "", username=user.username, hospital_id=user.hospital_id)
    refresh = create_refresh_token(user.user_id)
    normalized_role = normalize_role(user.role)
    return {
        "access_token": token,
        "refresh_token": refresh,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user_id": user.user_id,
        "role": user.role,
        "username": user.username,
        "hospital_id": user.hospital_id,
        "permissions": ROLE_PERMISSIONS.get(normalized_role, []),
    }


@router.get("/me")
def me(authorization: Optional[str] = Header(None)):
    """Return decoded JWT claims for the current bearer token."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Bearer token")
    token = authorization.split(" ", 1)[1]
    return decode_token(token)