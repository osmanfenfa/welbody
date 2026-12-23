"""
Idempotency-Key support for requests an offline device may send more than once.

The browser queues registrations and dispenses while offline and sends them when the
connection returns, each with a random Idempotency-Key. If a reply was lost and the same
request arrives again, the stored reply is returned instead of creating a second patient or
dispensing twice. Keys are per user and kept for KEEP_DAYS.
"""
import json
from datetime import timedelta
from typing import Optional

from fastapi import HTTPException, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.idempotency import IdempotencyRecord
from app.services.auth_service import utcnow

KEEP_DAYS = 7


def _valid(key: Optional[str]) -> Optional[str]:
    if key is None:
        return None
    key = key.strip()
    if not 8 <= len(key) <= 100 or not all(c.isalnum() or c in "-_" for c in key):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Idempotency-Key")
    return key


def replay(db: Session, current_user: dict, key: Optional[str], endpoint: str) -> Optional[JSONResponse]:
    key = _valid(key)
    if not key:
        return None
    rec = db.query(IdempotencyRecord).filter(
        IdempotencyRecord.user_id == current_user["user_id"], IdempotencyRecord.key == key).first()
    if not rec:
        return None
    if rec.endpoint != endpoint:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail="This Idempotency-Key was already used for a different request")
    return JSONResponse(status_code=rec.status_code, content=json.loads(rec.response_body),
                        headers={"Idempotent-Replay": "true"})


def save(db: Session, current_user: dict, key: Optional[str], endpoint: str, status_code: int, body) -> None:
    key = _valid(key)
    if not key:
        return
    db.add(IdempotencyRecord(
        hospital_id=current_user["hospital_id"], user_id=current_user["user_id"], key=key, endpoint=endpoint,
        status_code=status_code, response_body=json.dumps(jsonable_encoder(body)), created_at=utcnow(),
    ))
    try:
        db.query(IdempotencyRecord).filter(
            IdempotencyRecord.user_id == current_user["user_id"],
            IdempotencyRecord.created_at < utcnow() - timedelta(days=KEEP_DAYS),
        ).delete(synchronize_session=False)
        db.commit()
    except IntegrityError:  # the same key arrived twice at once: the first one won
        db.rollback()
