"""
Email sent by Welbody itself (the sign-up code). Goes through Brevo's web API (BREVO_API_KEY,
EMAIL_FROM), not SMTP: hosting platforms often block the SMTP ports.

Without a key: tests keep messages in `outbox`; a development server writes them to its own log;
a production server cannot send, and says so.
"""
import json
import urllib.error
import urllib.request

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)
URL = "https://api.brevo.com/v3/smtp/email"

# Messages "sent" in tests, newest last.
outbox: list[dict] = []


class EmailError(Exception):
    """It was not sent. The reason is in the server log."""


def enabled() -> bool:
    return bool(settings.BREVO_API_KEY and settings.EMAIL_FROM) or settings.ENVIRONMENT != "production"


def send(to: str, subject: str, text: str, html: str) -> None:
    if not (settings.BREVO_API_KEY and settings.EMAIL_FROM):
        if settings.ENVIRONMENT == "test":
            outbox.append({"to": to, "subject": subject, "text": text, "html": html})
        elif settings.ENVIRONMENT == "production":
            raise EmailError("BREVO_API_KEY and EMAIL_FROM are not set")
        else:
            log.warning("email not sent (no BREVO_API_KEY): %s", text)
        return
    body = {"sender": {"name": "Welbody", "email": settings.EMAIL_FROM}, "to": [{"email": to}],
            "subject": subject, "textContent": text, "htmlContent": html}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST", headers={
        "api-key": settings.BREVO_API_KEY, "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 (fixed https endpoint)
            r.read()
    except urllib.error.HTTPError as exc:
        # Brevo says why (wrong key, sender not verified, server address not allowed).
        reason = exc.read(500).decode("utf-8", "replace")
        log.error("email failed: Brevo answered %s: %s", exc.code, reason)
        raise EmailError(reason) from None
    except OSError as exc:
        log.error("email failed: %s", exc)
        raise EmailError(str(exc)) from None
