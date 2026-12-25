"""
Text messages (SMS) for what must reach people when the app is closed: critical lab
results to the doctor, and appointment reminders to patients.

Provider, set with SMS_PROVIDER:
- "africastalking" (AFRICASTALKING_USERNAME, AFRICASTALKING_API_KEY, optional SMS_SENDER_ID);
  covers Orange and Africell in Sierra Leone;
- "twilio" (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM);
- "log": messages are only recorded (development, tests);
- empty: SMS is off.

Every message is recorded in sms_messages (who, why, status), so the admin can see what was
sent. dedupe_key makes a reminder go once. Messages carry no diagnosis and no result value.
Sending happens after the request on a background thread, so a slow network never holds up
the ward.
"""
import base64
import json
import re
import threading
import urllib.parse
import urllib.request
from typing import Iterable, Optional

from sqlalchemy.orm import Session

from app.core import features
from app.core.config import settings
from app.core.logging import get_logger
from app.db.session import SessionLocal
from app.db.tenant import set_tenant
from app.models.hospital import Hospital
from app.models.sms import SmsMessage
from app.models.user import User
from app.services.ops_common import new_id, utcnow

log = get_logger(__name__)

# Messages "sent" with SMS_PROVIDER=log, newest last (tests read this).
outbox: list[dict] = []


def enabled() -> bool:
    return settings.SMS_PROVIDER in ("africastalking", "twilio", "log")


def normalise(phone: Optional[str]) -> Optional[str]:
    """International format (+232...) from what people type: 076 123 456, 23276123456, +232 76 123456."""
    if not phone:
        return None
    digits = re.sub(r"[^\d+]", "", str(phone))
    if digits.startswith("+"):
        n = "+" + re.sub(r"\D", "", digits)
    elif digits.startswith("00"):
        n = "+" + digits[2:]
    elif digits.startswith(settings.SMS_COUNTRY_CODE.lstrip("+")):
        n = "+" + digits
    elif digits.startswith("0"):
        n = settings.SMS_COUNTRY_CODE + digits[1:]
    else:
        n = settings.SMS_COUNTRY_CODE + digits
    return n if 10 <= len(n) <= 16 else None


def mask(phone: str) -> str:
    return phone[:-4].replace(phone[4:-4], "•" * len(phone[4:-4])) + phone[-4:] if len(phone) > 8 else phone


def _switched_off(db: Session, hospital_id: str) -> bool:
    row = db.query(Hospital.disabled_features).filter(Hospital.hospital_id == hospital_id).first()
    return bool(row) and "sms" in features.parse(row[0])


def queue(db: Session, hospital_id: str, phone: Optional[str], text: str, purpose: str,
          dedupe: Optional[str] = None) -> Optional[SmsMessage]:
    """Record a message to send (not committed). None when SMS is off (for everyone, or for this
    hospital by the Super Admin), the number is unusable, or this dedupe_key was already sent."""
    number = normalise(phone)
    if not enabled() or not number or _switched_off(db, hospital_id):
        return None
    if dedupe and db.query(SmsMessage.id).filter(SmsMessage.dedupe_key == dedupe).first():
        return None
    msg = SmsMessage(sms_id=new_id("SMS"), hospital_id=hospital_id, to_number=number, purpose=purpose,
                     body=text[:480], dedupe_key=dedupe, status="Queued")
    db.add(msg)
    if settings.SMS_PROVIDER == "log":
        msg.provider_ref, msg.status, msg.sent_at = _send(number, msg.body), "Sent", utcnow()
    else:
        db.flush()
        _after_commit(db, msg.sms_id, hospital_id)
    return msg


def send_to_staff(db: Session, user_ids: Iterable[Optional[str]], text: str, purpose: str = "alert",
                  dedupe: Optional[str] = None) -> int:
    ids = [u for u in dict.fromkeys(user_ids) if u]
    if not ids or not enabled():
        return 0
    n = 0
    for u in db.query(User).filter(User.user_id.in_(ids), User.is_active.is_(True)):
        if queue(db, u.hospital_id, u.phone, text, purpose, f"{dedupe}:{u.user_id}" if dedupe else None):
            n += 1
    return n


# ── delivery ───────────────────────────────────────────────────────────────────
def _after_commit(db: Session, sms_id: str, hospital_id: str) -> None:
    pending = db.info.setdefault("sms_pending", [])
    pending.append((sms_id, hospital_id))
    if len(pending) > 1:
        return

    from sqlalchemy import event

    def _go(session):
        for item in list(session.info.pop("sms_pending", [])):
            threading.Thread(target=_deliver, args=item, daemon=True).start()

    def _drop(session):
        session.info.pop("sms_pending", None)

    event.listen(db, "after_commit", _go, once=True)
    event.listen(db, "after_rollback", _drop, once=True)


def _deliver(sms_id: str, hospital_id: str) -> None:
    db = SessionLocal()
    try:
        set_tenant(db, hospital_id)
        msg = db.query(SmsMessage).filter(SmsMessage.sms_id == sms_id).first()
        if not msg or msg.status != "Queued":
            return
        try:
            msg.provider_ref = _send(msg.to_number, msg.body)
            msg.status, msg.sent_at = "Sent", utcnow()
        except Exception as exc:  # recorded for the admin; never raised into the ward's work
            msg.status, msg.error = "Failed", str(exc)[:300]
            log.warning("sms_failed", extra={"sms_id": sms_id, "error": str(exc)})
        db.commit()
    finally:
        db.close()


def _post(url: str, data: dict, headers: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 (fixed https endpoints)
        return json.loads(r.read() or b"{}")


def _send(number: str, text: str) -> Optional[str]:
    provider = settings.SMS_PROVIDER
    if provider == "log":
        outbox.append({"to": number, "text": text})
        return f"log-{len(outbox)}"
    if provider == "africastalking":
        data = {"username": settings.AFRICASTALKING_USERNAME, "to": number, "message": text}
        if settings.SMS_SENDER_ID:
            data["from"] = settings.SMS_SENDER_ID
        host = "api.sandbox.africastalking.com" if settings.AFRICASTALKING_USERNAME == "sandbox" else "api.africastalking.com"
        body = _post(f"https://{host}/version1/messaging", data,
                     {"apiKey": settings.AFRICASTALKING_API_KEY, "Accept": "application/json"})
        recipients = body.get("SMSMessageData", {}).get("Recipients") or [{}]
        first = recipients[0]
        if first.get("status") not in ("Success", "Sent"):
            raise RuntimeError(first.get("status") or body.get("SMSMessageData", {}).get("Message") or "not sent")
        return first.get("messageId")
    if provider == "twilio":
        sid = settings.TWILIO_ACCOUNT_SID
        auth = base64.b64encode(f"{sid}:{settings.TWILIO_AUTH_TOKEN}".encode()).decode()
        body = _post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                     {"To": number, "From": settings.TWILIO_FROM, "Body": text}, {"Authorization": f"Basic {auth}"})
        return body.get("sid")
    raise RuntimeError("SMS is not configured")
