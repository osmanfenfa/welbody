"""
Application settings, read from the environment (and a local .env file in development).

The app refuses to start when a security-critical setting is missing or weak,
rather than silently falling back to an insecure default.
"""
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(".") / ".env")

_MIN_SECRET_LENGTH = 32
_KNOWN_WEAK_SECRETS = {"change-this-in-production", "secret", "changeme", "your-secret-key"}


class ConfigError(RuntimeError):
    """Raised at startup when the environment is not safely configured."""


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    def __init__(self) -> None:
        self.ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development").lower()

        self.DATABASE_URL: str = os.getenv("DATABASE_URL", "")
        if not self.DATABASE_URL:
            raise ConfigError("DATABASE_URL is not set. See .env.example.")

        # SECRET_KEY is the older name, still accepted (and held to the same rules).
        secret = os.getenv("JWT_SECRET_KEY") or os.getenv("SECRET_KEY", "")
        if not secret:
            raise ConfigError(
                "JWT_SECRET_KEY is not set. Generate one with: "
                "python -c \"import secrets; print(secrets.token_urlsafe(64))\""
            )
        if len(secret) < _MIN_SECRET_LENGTH or secret.lower() in _KNOWN_WEAK_SECRETS:
            raise ConfigError(f"JWT_SECRET_KEY must be a random value of at least {_MIN_SECRET_LENGTH} characters.")
        self.JWT_SECRET_KEY: str = secret
        self.JWT_ALGORITHM: str = "HS256"

        # Short-lived access tokens; long-lived, revocable refresh tokens.
        self.ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15"))
        self.REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

        # Refresh token cookie. In production the API must be served over HTTPS.
        self.REFRESH_COOKIE_NAME: str = "wb_refresh"
        self.REFRESH_COOKIE_PATH: str = "/auth"
        self.COOKIE_SECURE: bool = _bool("COOKIE_SECURE", self.ENVIRONMENT == "production")
        # "lax" when the frontend and API share a site; "none" (requires Secure) when cross-site.
        self.COOKIE_SAMESITE: str = os.getenv("COOKIE_SAMESITE", "lax").lower()
        if self.COOKIE_SAMESITE not in {"lax", "strict", "none"}:
            raise ConfigError("COOKIE_SAMESITE must be one of: lax, strict, none")
        if self.COOKIE_SAMESITE == "none" and not self.COOKIE_SECURE:
            raise ConfigError("COOKIE_SAMESITE=none requires COOKIE_SECURE=true")

        # A browser where someone signed in with their password may sign them in by ID card
        # for this many days; elsewhere card sign-in asks for the password.
        self.DEVICE_COOKIE_NAME: str = "wb_device"
        self.TRUSTED_DEVICE_DAYS: int = int(os.getenv("TRUSTED_DEVICE_DAYS", "90"))

        # Brute-force protection
        self.MAX_FAILED_LOGINS: int = int(os.getenv("MAX_FAILED_LOGINS", "5"))
        self.LOCKOUT_MINUTES: int = int(os.getenv("LOCKOUT_MINUTES", "15"))

        self.ALLOWED_ORIGINS: list[str] = [
            o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()
        ]
        self.LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()
        # API docs expose the full attack surface; off by default in production.
        self.ENABLE_DOCS: bool = _bool("ENABLE_DOCS", self.ENVIRONMENT != "production")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
