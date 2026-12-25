"""
Proves the new hospital admin's email address before anything is created.

1. POST /admin/signup/email-code checks the form and emails a 6-digit code. The browser gets a
   signed token holding the address and a keyed hash of the code, so nothing is stored yet.
2. POST /admin/signup carries the token and the code. Only a match creates the account.

A code lasts 15 minutes, allows 5 tries and creates one account. Tries are counted in memory
(app/core/rate_limit.py), like the sign-in limits.
"""
import hashlib
import hmac
import math
import secrets
from datetime import datetime, timedelta, timezone
from html import escape
from uuid import uuid4

import jwt
from fastapi import HTTPException, status

from app.core.config import settings
from app.core.rate_limit import limiter
from app.services import email_service

MINUTES = 15
TRIES = 5
CODES_PER_ADDRESS_PER_HOUR = 5


def _digest(code: str, jti: str) -> str:
    return hmac.new(settings.JWT_SECRET_KEY.encode(), f"signup-email:{jti}:{code}".encode(), hashlib.sha256).hexdigest()


def _refuse(code: str, message: str, http: int = status.HTTP_400_BAD_REQUEST) -> HTTPException:
    return HTTPException(status_code=http, detail={"code": code, "message": message})


def send_code(email: str) -> str:
    """Emails a new code and returns the token that goes with it."""
    if not email_service.enabled():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Sign-up is closed for now: Welbody cannot send emails yet. Contact Welbody support.")
    wait = limiter.hit(f"signup-email:{email.lower()}", CODES_PER_ADDRESS_PER_HOUR, 3600)
    if wait:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, headers={"Retry-After": str(math.ceil(wait))},
                            detail=f"Too many codes were sent to this address. Try again in {math.ceil(wait / 60)} minute(s).")
    code, jti = f"{secrets.randbelow(10 ** 6):06d}", uuid4().hex
    text = (f"Your Welbody code is {code}\n\nEnter it on the sign-up page to confirm your email address. "
            f"It works for {MINUTES} minutes.\n\nIf you did not sign up, ignore this email: no account is created.")
    html = "".join(f"<p>{escape(p)}</p>" for p in text.split("\n\n")[1:])
    html = (f'<div style="font-family:Arial,sans-serif;font-size:15px;color:#0f172a"><p>Your Welbody code is</p>'
            f'<p style="font-size:30px;font-weight:bold;letter-spacing:6px">{code}</p>{html}</div>')
    try:
        email_service.send(email, f"{code} is your Welbody code", text, html)
    except email_service.EmailError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY,
                            detail="We could not send the email. Check the address and try again.") from None
    return jwt.encode({"type": "signup_email", "sub": email, "jti": jti, "h": _digest(code, jti),
                       "exp": datetime.now(timezone.utc) + timedelta(minutes=MINUTES)},
                      settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def check(email: str | None, token: str | None, code: str | None) -> str:
    """Refuses unless this code was sent to this address. Returns the code's id for `use`."""
    if not (email and token and code):
        raise _refuse("email_not_verified", "Verify your email address first.")
    expired = _refuse("email_code_expired", "This code has expired. Ask for a new one.")
    try:
        claims = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM],
                            options={"require": ["exp", "sub", "jti", "h"]})
    except jwt.PyJWTError:
        raise expired from None
    if claims.get("type") != "signup_email" or claims["sub"].lower() != email.lower():
        raise _refuse("email_not_verified", "Verify your email address first.")
    if limiter.hit(f"signup-code:{claims['jti']}", TRIES, MINUTES * 60):
        raise _refuse("email_code_expired", "Too many wrong codes. Ask for a new one.")
    if not hmac.compare_digest(_digest(code.strip(), claims["jti"]), claims["h"]):
        raise _refuse("email_code_wrong", "That code is not right. Check the newest email from Welbody.")
    return claims["jti"]


def use(jti: str) -> None:
    """One code, one account. Call right before creating it."""
    if limiter.hit(f"signup-used:{jti}", 1, MINUTES * 60):
        raise _refuse("email_code_expired", "This code was already used. Ask for a new one.")
