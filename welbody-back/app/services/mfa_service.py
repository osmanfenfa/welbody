"""
Two-step sign-in with an authenticator app (TOTP, RFC 6238: 6 digits, 30-second steps,
SHA-1 — what Google Authenticator, Microsoft Authenticator, Authy and 1Password use).

Flow (see app/api/auth.py):
1. Password accepted for an account that needs a second step -> 428 with a short-lived
   `mfa_token` (a JWT of type "mfa", valid 5 minutes) and code mfa_required or mfa_setup_required.
2. Setup: POST /auth/mfa/setup returns the secret as a QR code; POST /auth/mfa/enable with the
   first code turns it on and returns 10 one-time recovery codes (shown once, stored hashed).
3. Sign-in: POST /auth/mfa/verify with a code from the app, or a recovery code.

A code is accepted once: the last used time step is stored, so a code seen over someone's
shoulder cannot be replayed within its 30 seconds.
"""
import base64
import hashlib
import hmac
import json
import secrets
import struct
import time
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import quote
from uuid import uuid4

from fastapi import HTTPException, status
import jwt
from jwt import PyJWTError as JWTError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import SUPER_ADMIN, normalize_role
from app.models.user import User
from app.services import hospital_status

STEP_SECONDS = 30
DIGITS = 6
DRIFT_STEPS = 1  # accept the previous and next code too (clock drift)
MFA_TOKEN_MINUTES = 5
RECOVERY_CODES = 10

_BAD_CODE = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="That code is not right. Try the current code from your app.")
_EXPIRED = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="This sign-in has expired. Sign in again.")


# ── TOTP ────────────────────────────────────────────────────────────────────
def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _key(secret: str) -> bytes:
    padded = secret.upper() + "=" * (-len(secret) % 8)
    return base64.b32decode(padded)


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10 ** DIGITS).zfill(DIGITS)


def current_step(now: Optional[float] = None) -> int:
    return int((now if now is not None else time.time()) // STEP_SECONDS)


def matching_step(secret: str, code: str, now: Optional[float] = None) -> Optional[int]:
    code = "".join(ch for ch in code if ch.isdigit())
    if len(code) != DIGITS:
        return None
    step = current_step(now)
    for candidate in range(step - DRIFT_STEPS, step + DRIFT_STEPS + 1):
        if hmac.compare_digest(code_at(secret, candidate), code):
            return candidate
    return None


def otpauth_uri(secret: str, account: str) -> str:
    issuer = settings.MFA_ISSUER
    label = quote(f"{issuer}:{account}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}"


def qr_svg(text: str) -> str:
    from reportlab.graphics import renderSVG
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing

    widget = QrCodeWidget(text, barLevel="M")
    x1, y1, x2, y2 = widget.getBounds()
    size = 220
    drawing = Drawing(size, size, transform=[size / (x2 - x1), 0, 0, size / (y2 - y1), 0, 0])
    drawing.add(widget)
    svg = renderSVG.drawToString(drawing)
    return svg[svg.index("<svg"):]


# ── Recovery codes ──────────────────────────────────────────────────────────
def _hash_code(code: str) -> str:
    return hashlib.sha256(code.replace("-", "").strip().lower().encode()).hexdigest()


def new_recovery_codes() -> tuple[list[str], str]:
    codes = [f"{secrets.token_hex(2)}-{secrets.token_hex(2)}-{secrets.token_hex(2)}" for _ in range(RECOVERY_CODES)]
    return codes, json.dumps([_hash_code(c) for c in codes])


def _use_recovery_code(user: User, code: str) -> bool:
    try:
        hashes = json.loads(user.mfa_recovery_codes or "[]")
    except ValueError:
        return False
    wanted = _hash_code(code)
    for h in hashes:
        if hmac.compare_digest(h, wanted):
            hashes.remove(h)
            user.mfa_recovery_codes = json.dumps(hashes)
            return True
    return False


def recovery_codes_left(user: User) -> int:
    try:
        return len(json.loads(user.mfa_recovery_codes or "[]"))
    except ValueError:
        return 0


# ── Policy ──────────────────────────────────────────────────────────────────
def is_enabled(user: User) -> bool:
    return bool(user.mfa_enabled_at and user.mfa_secret)


def required_for(user: User) -> bool:
    # Always for the Super Admin, whatever the settings say: that account reaches every hospital.
    role = normalize_role(user.role)
    return is_enabled(user) or role == SUPER_ADMIN or (settings.ADMIN_MFA_REQUIRED and role == "ADMIN")


# ── The short-lived token between the password step and the code step ───────
def issue_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": user.user_id, "type": "mfa", "jti": uuid4().hex, "iat": now,
         "exp": now + timedelta(minutes=MFA_TOKEN_MINUTES)},
        settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM,
    )


def user_from_token(db: Session, token: str) -> User:
    try:
        claims = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        raise _EXPIRED from None
    if claims.get("type") != "mfa" or not claims.get("sub"):
        raise _EXPIRED
    user = db.query(User).filter(User.user_id == claims["sub"]).first()
    if not user or not user.is_active:
        raise _EXPIRED
    hospital_status.ensure_open(db, user)
    return user


def challenge(user: User) -> HTTPException:
    """The 428 answer after a correct password, asking for the second step."""
    setup = not is_enabled(user)
    return HTTPException(
        status_code=status.HTTP_428_PRECONDITION_REQUIRED,
        detail={
            "code": "mfa_setup_required" if setup else "mfa_required",
            "message": ("Admins must turn on two-step sign-in. Scan the code with an authenticator app."
                        if setup else "Enter the 6-digit code from your authenticator app."),
            "mfa_token": issue_token(user),
            "name": user.full_name or user.username,
        },
    )


# ── Steps ───────────────────────────────────────────────────────────────────
def start_setup(db: Session, user: User) -> dict:
    if is_enabled(user):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Two-step sign-in is already on.")
    user.mfa_secret = new_secret()
    db.commit()
    uri = otpauth_uri(user.mfa_secret, user.username)
    return {"secret": user.mfa_secret, "otpauth_uri": uri, "qr_svg": qr_svg(uri)}


def _check_code(user: User, code: str) -> bool:
    step = matching_step(user.mfa_secret, code)
    if step is None or (user.mfa_last_step is not None and step <= user.mfa_last_step):
        return False
    user.mfa_last_step = step
    return True


def enable(db: Session, user: User, code: str) -> list[str]:
    if is_enabled(user):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Two-step sign-in is already on.")
    if not user.mfa_secret:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Start the setup first.")
    if not _check_code(user, code):
        db.commit()
        raise _BAD_CODE
    codes, hashed = new_recovery_codes()
    user.mfa_recovery_codes = hashed
    user.mfa_enabled_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return codes


def verify(db: Session, user: User, code: str) -> str:
    """Returns how the step was passed: "totp" or "recovery_code"."""
    if not is_enabled(user):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Two-step sign-in is not set up.")
    if _check_code(user, code):
        db.commit()
        return "totp"
    if len(code.replace("-", "").strip()) == 12 and _use_recovery_code(user, code):
        db.commit()
        return "recovery_code"
    db.commit()
    raise _BAD_CODE


def reset(user: User) -> None:
    """Turn two-step sign-in off (used by scripts/reset_mfa.py when a phone is lost)."""
    user.mfa_secret = None
    user.mfa_enabled_at = None
    user.mfa_recovery_codes = None
    user.mfa_last_step = None
