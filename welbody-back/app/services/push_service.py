"""
Web Push: alerts on a phone or computer while Welbody is closed (the browser's own push
service delivers them; nothing to install). Each notification the app creates (task due,
lab result, swap request, training reminder...) is also pushed to the person's devices.

Keys: VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY (make them with
`python -m scripts.generate_vapid_keys`), VAPID_SUBJECT (mailto: or https: contact).
Messages carry the same lock-screen-safe text as the in-app notification: no patient
names, no results. A device that the push service reports as gone is removed.
"""
import hashlib
import json
import threading
from typing import Iterable, Optional

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.db.session import SessionLocal
from app.db.tenant import set_tenant
from app.models.push import PushSubscription
from app.services.ops_common import utcnow

log = get_logger(__name__)

# Pushes "sent" in tests (ENVIRONMENT=test), newest last.
sent: list[dict] = []


def enabled() -> bool:
    return bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY)


def endpoint_hash(endpoint: str) -> str:
    return hashlib.sha256(endpoint.encode()).hexdigest()


def queue(db: Session, hospital_id: str, user_ids: Iterable[str], title: str, body: Optional[str],
          link: Optional[str]) -> None:
    """Push after the current transaction commits (never when it rolls back)."""
    ids = [u for u in dict.fromkeys(user_ids) if u]
    if not ids or not (enabled() or settings.ENVIRONMENT == "test"):
        return
    pending = db.info.setdefault("push_pending", [])
    pending.append((hospital_id, ids, {"title": title, "body": body or "", "link": link or "/notifications"}))
    if len(pending) > 1:
        return

    def _go(session):
        for item in session.info.pop("push_pending", []):
            if settings.ENVIRONMENT == "test":
                sent.append({"user_ids": item[1], **item[2]})
            else:
                threading.Thread(target=_deliver, args=item, daemon=True).start()

    def _drop(session):
        session.info.pop("push_pending", None)

    event.listen(db, "after_commit", _go, once=True)
    event.listen(db, "after_rollback", _drop, once=True)


def _deliver(hospital_id: str, user_ids: list[str], message: dict) -> None:
    from pywebpush import WebPushException, webpush

    db = SessionLocal()
    try:
        set_tenant(db, hospital_id)
        subs = db.query(PushSubscription).filter(PushSubscription.user_id.in_(user_ids)).all()
        payload = json.dumps(message)
        for s in subs:
            try:
                webpush({"endpoint": s.endpoint, "keys": {"p256dh": s.p256dh, "auth": s.auth}}, payload,
                        vapid_private_key=settings.VAPID_PRIVATE_KEY, vapid_claims={"sub": settings.VAPID_SUBJECT},
                        ttl=3600, timeout=10)
                s.last_sent_at = utcnow()
            except WebPushException as exc:
                status = getattr(exc.response, "status_code", None)
                if status in (404, 410):  # the browser unsubscribed or the app was removed
                    db.delete(s)
                else:
                    log.warning("push_failed", extra={"status": status, "error": str(exc)[:200]})
            except Exception as exc:  # network trouble: try again with the next alert
                log.warning("push_failed", extra={"error": str(exc)[:200]})
        db.commit()
    finally:
        db.close()
