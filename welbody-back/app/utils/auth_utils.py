import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Literal, Optional
from uuid import uuid4

import bcrypt
from fastapi import HTTPException, status
import jwt
from jwt import PyJWTError as JWTError

from app.core.config import settings

_BCRYPT_SHA256_PREFIX = "bcrypt_sha256$"
_BCRYPT_MAX_BYTES = 72

TokenType = Literal["access", "refresh"]

_INVALID_TOKEN = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Invalid or expired token",
    headers={"WWW-Authenticate": "Bearer"},
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hashable_password(password: str) -> bytes:
    return hashlib.sha256(password.encode("utf-8")).digest()


def encode_access_token(user_id: str, role: str, username: Optional[str] = None, hospital_id: Optional[str] = None) -> str:
    now = _now()
    payload: Dict[str, Any] = {
        "sub": user_id,
        "role": role,
        "type": "access",
        "jti": uuid4().hex,
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    if username:
        payload["username"] = username
    if hospital_id:
        payload["hospital_id"] = hospital_id
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def encode_refresh_token(user_id: str, jti: str, family_id: str, expires_at: datetime) -> str:
    payload = {
        "sub": user_id,
        "type": "refresh",
        "jti": jti,
        "fam": family_id,
        "iat": _now(),
        "exp": expires_at,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str, expected_type: TokenType) -> Dict[str, Any]:
    """Verify signature, expiry and token type. Never reveals why a token was rejected."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        raise _INVALID_TOKEN from None
    if payload.get("type") != expected_type or not payload.get("sub") or not payload.get("jti"):
        raise _INVALID_TOKEN
    return payload


def hash_password(password: str) -> str:
    if not password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password is required")
    bcrypt_hash = bcrypt.hashpw(_hashable_password(password), bcrypt.gensalt()).decode("utf-8")
    return f"{_BCRYPT_SHA256_PREFIX}{bcrypt_hash}"


# Used to spend the same time on unknown usernames as on wrong passwords,
# so response timing does not reveal which usernames exist.
_DUMMY_HASH = hash_password("timing-equalizer-not-a-real-password")


def verify_password(plain_password: str, hashed_password: Optional[str]) -> bool:
    if not plain_password or not hashed_password:
        return False
    try:
        if hashed_password.startswith(_BCRYPT_SHA256_PREFIX):
            stored_hash = hashed_password.removeprefix(_BCRYPT_SHA256_PREFIX)
            return bcrypt.checkpw(_hashable_password(plain_password), stored_hash.encode("utf-8"))
        # Backward compatibility: plain bcrypt hashes without prefix
        plain_bytes = plain_password.encode("utf-8")
        if len(plain_bytes) > _BCRYPT_MAX_BYTES:
            return False
        return bcrypt.checkpw(plain_bytes, hashed_password.encode("utf-8"))
    except ValueError:
        return False


def burn_password_check(plain_password: str) -> None:
    verify_password(plain_password or "x", _DUMMY_HASH)
