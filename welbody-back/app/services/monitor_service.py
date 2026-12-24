"""
Monitoring: turn suspicious patterns into security alerts.

- Failed sign-ins: more than ALERT_FAILED_LOGINS in 15 minutes for one hospital or one IP.
- Rate limit reached: an address was blocked from signing in.
- Server errors: more than ALERT_SERVER_ERRORS 5xx responses in 5 minutes (platform-wide).
- Data exports: more than ALERT_EXPORTS_PER_HOUR exports by one account in an hour.
- Emergency access: every break-glass grant.

Each alert is stored in security_alerts (shown to that hospital's admin), written to the log,
and sent to ALERT_WEBHOOK_URL if set (app/services/offsite.py). The same alert is raised at
most once per window, so a flood produces one alert, not thousands.
"""
import json
import threading
import time
from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger
from app.core.rate_limit import SlidingWindowLimiter
from app.services import offsite

logger = get_logger(__name__)

_counts = SlidingWindowLimiter()
_cooldown: dict[str, float] = {}
_lock = threading.Lock()


def _first_in_window(key: str, window_seconds: int) -> bool:
    now = time.monotonic()
    with _lock:
        if _cooldown.get(key, 0) > now:
            return False
        _cooldown[key] = now + window_seconds
        if len(_cooldown) > 10_000:
            for k in [k for k, until in _cooldown.items() if until <= now]:
                del _cooldown[k]
        return True


def _over(key: str, threshold: int, window_seconds: int) -> bool:
    """Count one event; True once the count passes the threshold within the window."""
    return _counts.hit(key, threshold, window_seconds) > 0


def raise_alert(hospital_id: Optional[str], kind: str, severity: str, message: str, details: Optional[dict] = None) -> None:
    event = {"hospital_id": hospital_id, "kind": kind, "severity": severity, "message": message, "details": details}
    offsite.alert(event)
    from app.db.session import AuditSessionLocal
    from app.db.tenant import system_access
    from app.models.security_alert import SecurityAlert

    db = AuditSessionLocal()
    try:
        with system_access(db):
            db.add(SecurityAlert(
                hospital_id=hospital_id, kind=kind, severity=severity, message=message[:300],
                details=json.dumps(details, default=str) if details else None,
            ))
            db.commit()
    except Exception:
        db.rollback()
        logger.exception("failed to store security alert", extra={"kind": kind})
    finally:
        db.close()


def failed_login(hospital_id: Optional[str], ip: Optional[str], username: Optional[str] = None) -> None:
    window = 15 * 60
    threshold = settings.ALERT_FAILED_LOGINS
    if hospital_id and _over(f"fail:h:{hospital_id}", threshold, window) and _first_in_window(f"alert:fail:h:{hospital_id}", window):
        raise_alert(hospital_id, "failed_logins", "warning",
                    f"More than {threshold} failed sign-ins to this hospital's accounts in 15 minutes.",
                    {"last_username": username, "last_ip": ip})
    if ip and _over(f"fail:ip:{ip}", threshold, window) and _first_in_window(f"alert:fail:ip:{ip}", window):
        raise_alert(hospital_id, "failed_logins_ip", "warning",
                    f"More than {threshold} failed sign-ins from one address ({ip}) in 15 minutes.",
                    {"ip": ip, "last_username": username})


def rate_limited(bucket: str, ip: str) -> None:
    if _first_in_window(f"alert:rl:{bucket}:{ip}", 3600):
        raise_alert(None, "rate_limited", "warning", f"Address {ip} reached the {bucket} limit and was blocked.",
                    {"ip": ip, "bucket": bucket})


def server_error(path: str) -> None:
    window = 5 * 60
    if _over("5xx", settings.ALERT_SERVER_ERRORS, window) and _first_in_window("alert:5xx", window):
        raise_alert(None, "server_errors", "critical",
                    f"More than {settings.ALERT_SERVER_ERRORS} server errors in 5 minutes.", {"last_path": path})


def data_export(hospital_id: str, user_id: str, username: str, what: str) -> None:
    window = 3600
    threshold = settings.ALERT_EXPORTS_PER_HOUR
    if _over(f"export:{user_id}", threshold, window) and _first_in_window(f"alert:export:{user_id}", window):
        raise_alert(hospital_id, "bulk_export", "critical",
                    f"{username} exported data more than {threshold} times in an hour.",
                    {"user_id": user_id, "username": username, "last_export": what})


def break_glass(hospital_id: str, username: str, patient_id: str, reason: str) -> None:
    raise_alert(hospital_id, "break_glass", "warning",
                f"{username} used emergency access to patient {patient_id}.",
                {"username": username, "patient_id": patient_id, "reason": reason})


def reset() -> None:
    """For tests."""
    _counts.reset()
    with _lock:
        _cooldown.clear()
