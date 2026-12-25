"""
A hospital's status, and what it means for its staff.

pending      signed up, waiting for the Super Admin
active       normal use
rejected     the sign-up was refused
suspended    stopped for now
deactivated  closed

Only an active hospital's accounts can sign in or make a request (also checked on every
request and every session renewal, so a change takes effect at once). Data is always kept.
"""
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.hospital import Hospital
from app.models.user import User

PENDING, ACTIVE, REJECTED, SUSPENDED, DEACTIVATED = "pending", "active", "rejected", "suspended", "deactivated"
STATUSES = (PENDING, ACTIVE, REJECTED, SUSPENDED, DEACTIVATED)

# action: (allowed from, becomes, a reason is needed)
ACTIONS = {
    "approve": ((PENDING, REJECTED), ACTIVE, False),
    "reject": ((PENDING,), REJECTED, True),
    "suspend": ((ACTIVE,), SUSPENDED, True),
    "deactivate": ((ACTIVE, SUSPENDED), DEACTIVATED, True),
    "reactivate": ((SUSPENDED, DEACTIVATED), ACTIVE, False),
}


def _contact() -> str:
    where = " or ".join(x for x in (settings.SUPPORT_EMAIL, settings.SUPPORT_WHATSAPP) if x)
    return f"Contact Welbody support{': ' + where if where else ''}."


def message(state: Optional[str], reason: Optional[str] = None) -> str:
    said = {
        PENDING: "Your hospital is waiting for approval. You can sign in once it is approved.",
        REJECTED: "Your hospital's sign-up was not approved.",
        SUSPENDED: "Your hospital's account is suspended.",
        DEACTIVATED: "Your hospital's account is closed.",
    }.get(state or "", "Your hospital's account is not active.")
    why = f" Reason: {reason}" if reason and state in (REJECTED, SUSPENDED, DEACTIVATED) else ""
    if why and why[-1] not in ".!?":
        why += "."
    return f"{said}{why} {_contact()}"


def of(db: Session, user: User) -> Optional[Hospital]:
    if not user.hospital_id:
        return None
    return db.query(Hospital).filter(Hospital.hospital_id == user.hospital_id).first()


def is_open(db: Session, user: User) -> bool:
    if not user.hospital_id:
        return True
    h = of(db, user)
    return bool(h and h.status == ACTIVE)


def ensure_open(db: Session, user: User) -> None:
    """After the password (or card) was accepted: refuse with the reason if the hospital is not active."""
    if user.hospital_id and not is_open(db, user):
        h = of(db, user)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail=message(h.status if h else None, h.status_reason if h else None))
