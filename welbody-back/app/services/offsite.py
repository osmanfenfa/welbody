"""
Copies of audit events and alerts that live outside the database.

Every event is written as a JSON line to stdout (logger "welbody.audit"/"welbody.alert"),
which the hosting platform keeps and can forward to a log service. If AUDIT_WEBHOOK_URL /
ALERT_WEBHOOK_URL is set, events are also POSTed there by a background thread, so a slow
or unreachable receiver never delays a request. Someone who can edit the database still
cannot change these copies.
"""
import json
import queue
import threading
import urllib.request
from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)
_audit_log = get_logger("welbody.audit")
_alert_log = get_logger("welbody.alert")

_queue: "queue.Queue[tuple[str, dict]]" = queue.Queue(maxsize=5000)
_worker: Optional[threading.Thread] = None
_lock = threading.Lock()


def _post(url: str, body: dict) -> None:
    data = json.dumps(body, default=str).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=5):  # noqa: S310 (URL comes from configuration)
        pass


def _run() -> None:
    while True:
        url, body = _queue.get()
        try:
            _post(url, body)
        except Exception as exc:  # never let the sender die
            logger.warning("off-site copy failed", extra={"error": type(exc).__name__})


def _send(url: str, body: dict) -> None:
    global _worker
    if not url:
        return
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, name="offsite-sender", daemon=True)
            _worker.start()
    try:
        _queue.put_nowait((url, body))
    except queue.Full:
        logger.error("off-site queue full: copy dropped (the stdout copy was still written)")


def audit(event: dict) -> None:
    _audit_log.info("audit", extra={"audit": event})
    _send(settings.AUDIT_WEBHOOK_URL, {"type": "audit", **event})


def alert(event: dict) -> None:
    _alert_log.warning("security alert", extra={"alert": event})
    _send(settings.ALERT_WEBHOOK_URL, {"type": "alert", **event})
