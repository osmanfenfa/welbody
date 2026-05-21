import hashlib
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional
import bcrypt
from fastapi import HTTPException, status
from jose import JWTError, jwt
from app.core.config import settings

_BCRYPT_SHA256_PREFIX = "bcrypt_sha256$"
_BCRYPT_MAX_BYTES = 72


def _hashable_password(password: str) -> bytes:
    return hashlib.sha256(password.encode("utf-8")).digest()


def encode_token(user_id: str, role: str, username: Optional[str] = None, hospital_id: Optional[str] = None) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: Dict = {
        "sub": user_id,
        "role": role,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "access",
    }
    if username:
        payload["username"] = username
    if hospital_id:
        payload["hospital_id"] = hospital_id
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(user_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload: Dict = {
        "sub": user_id,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "refresh",
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> Dict[str, str]:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        user_id: Optional[str] = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token: missing subject")
        return {
            "user_id": user_id,
            "role": payload.get("role") or "",
            "username": payload.get("username", ""),
            "hospital_id": payload.get("hospital_id"),
        }
    except JWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Token error: {exc}") from exc


def hash_password(password: str) -> str:
    if not password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password is required")
    bcrypt_hash = bcrypt.hashpw(_hashable_password(password), bcrypt.gensalt()).decode("utf-8")
    return f"{_BCRYPT_SHA256_PREFIX}{bcrypt_hash}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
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
    except (ValueError, Exception):
        return False
