"""
Per-IP rate limits for sign-in, ID-card sign-in, two-step codes and hospital signup.

Account lockout (auth_service) stops guessing one account's password; this stops one
address trying many accounts. Counts are kept in memory per API process: with several
workers or servers each one counts separately, so put a limit at the proxy as well
(e.g. nginx limit_req, Cloudflare rate limiting) when running more than one.
"""
import math
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: int) -> float:
        """Record one attempt. Returns 0 if allowed, else seconds until the next one is."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return hits[0] + window_seconds - now
            hits.append(now)
            if len(self._hits) > 50_000:  # drop idle keys so memory stays bounded
                for k in [k for k, v in self._hits.items() if not v][:10_000]:
                    del self._hits[k]
            return 0.0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def enforce(request: Request, bucket: str, limit: int, window_seconds: int) -> None:
    wait = limiter.hit(f"{bucket}:{client_ip(request)}", limit, window_seconds)
    if wait:
        from app.services import monitor_service  # avoid an import cycle at startup
        monitor_service.rate_limited(bucket, client_ip(request))
        retry = max(1, math.ceil(wait))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many attempts from this network. Try again in {max(1, math.ceil(retry / 60))} minute(s).",
            headers={"Retry-After": str(retry)},
        )


def sign_in(request: Request) -> None:
    """FastAPI dependency for every sign-in route (password, ID card, two-step code)."""
    from app.core.config import settings
    enforce(request, "sign-in", settings.LOGIN_ATTEMPTS_PER_IP, settings.LOGIN_WINDOW_MINUTES * 60)


def signup(request: Request) -> None:
    from app.core.config import settings
    enforce(request, "signup", settings.SIGNUPS_PER_IP_PER_HOUR, 3600)


def signup_code(request: Request) -> None:
    """Emails cost money and can annoy people: a few more than sign-ups, for mistakes and resends."""
    from app.core.config import settings
    enforce(request, "signup-code", settings.SIGNUPS_PER_IP_PER_HOUR * 3, 3600)
