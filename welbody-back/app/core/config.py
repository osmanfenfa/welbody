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

        # Brute-force protection: per account (lockout) and per IP address (rate limit).
        self.MAX_FAILED_LOGINS: int = int(os.getenv("MAX_FAILED_LOGINS", "5"))
        self.LOCKOUT_MINUTES: int = int(os.getenv("LOCKOUT_MINUTES", "15"))
        self.LOGIN_ATTEMPTS_PER_IP: int = int(os.getenv("LOGIN_ATTEMPTS_PER_IP", "20"))
        self.LOGIN_WINDOW_MINUTES: int = int(os.getenv("LOGIN_WINDOW_MINUTES", "15"))
        self.SIGNUPS_PER_IP_PER_HOUR: int = int(os.getenv("SIGNUPS_PER_IP_PER_HOUR", "5"))

        # Database connections held by this process (per worker). Requests share the main pool;
        # audit and alert writes use a small separate pool so they never wait for a connection
        # held by the request they are recording. Keep the total under the database's limit
        # (Supabase: the pooler's pool size).
        self.DB_POOL_SIZE: int = int(os.getenv("DB_POOL_SIZE", "10"))
        self.DB_MAX_OVERFLOW: int = int(os.getenv("DB_MAX_OVERFLOW", "10"))
        self.DB_POOL_TIMEOUT: int = int(os.getenv("DB_POOL_TIMEOUT", "15"))
        self.DB_AUDIT_POOL_SIZE: int = int(os.getenv("DB_AUDIT_POOL_SIZE", "3"))
        # Behind a reverse proxy, run uvicorn with --proxy-headers --forwarded-allow-ips=<proxy ip>
        # so request.client.host is the real client address.

        # Two-step sign-in (authenticator app) for ADMIN accounts.
        self.ADMIN_MFA_REQUIRED: bool = _bool("ADMIN_MFA_REQUIRED", True)
        # A new hospital waits until the Super Admin approves it (app/api/platform.py).
        self.HOSPITAL_APPROVAL_REQUIRED: bool = _bool("HOSPITAL_APPROVAL_REQUIRED", True)
        # The new hospital admin proves their email address with a code before the account is
        # created (app/services/signup_email.py). Sent through Brevo; EMAIL_FROM is a sender
        # verified there.
        self.EMAIL_VERIFICATION_REQUIRED: bool = _bool("EMAIL_VERIFICATION_REQUIRED", True)
        self.BREVO_API_KEY: str = os.getenv("BREVO_API_KEY", "").strip()
        self.EMAIL_FROM: str = os.getenv("EMAIL_FROM", "").strip()
        self.MFA_ISSUER: str = os.getenv("MFA_ISSUER", "Welbody")

        # Sign out after this long without activity. The browser signs out after
        # IDLE_TIMEOUT_MINUTES; the server refuses to renew a session left idle longer
        # than that plus one access-token lifetime.
        self.IDLE_TIMEOUT_MINUTES: int = int(os.getenv("IDLE_TIMEOUT_MINUTES", "30"))

        # Field-level encryption for the most sensitive clinical text.
        # Comma-separated Fernet keys: the first encrypts, all of them decrypt (key rotation).
        # Generate: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
        keys = [k.strip() for k in os.getenv("FIELD_ENCRYPTION_KEYS", "").split(",") if k.strip()]
        if not keys and self.ENVIRONMENT != "test":
            raise ConfigError(
                "FIELD_ENCRYPTION_KEYS is not set. Generate one with: "
                "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\" "
                "and keep a copy somewhere safe: encrypted records cannot be read without it."
            )
        self.FIELD_ENCRYPTION_KEYS: list[str] = keys

        # Doctors open the records of their own patients (care team). Anyone else's record
        # needs emergency ("break-glass") access with a reason, which alerts the admin.
        # Set to "hospital" to let every doctor open every patient of the hospital.
        self.DOCTOR_ACCESS_SCOPE: str = os.getenv("DOCTOR_ACCESS_SCOPE", "care_team").lower()
        if self.DOCTOR_ACCESS_SCOPE not in {"care_team", "hospital"}:
            raise ConfigError("DOCTOR_ACCESS_SCOPE must be care_team or hospital")
        self.BREAK_GLASS_HOURS: int = int(os.getenv("BREAK_GLASS_HOURS", "4"))
        # The hospital's clock relative to UTC, in minutes (Sierra Leone: 0). Shift times are
        # local; clock-in is allowed from an hour before a shift starts until it ends.
        self.LOCAL_UTC_OFFSET_MINUTES: int = int(os.getenv("LOCAL_UTC_OFFSET_MINUTES", "0"))
        # "Patient waiting over 2 hours" goes to the triage lead after this many minutes.
        self.WAIT_ALERT_MINUTES: int = int(os.getenv("WAIT_ALERT_MINUTES", "120"))
        # Licences and training expiring within this many days raise an alert.
        self.CREDENTIAL_ALERT_DAYS: int = int(os.getenv("CREDENTIAL_ALERT_DAYS", "60"))

        # Training videos and pictures are stored on Cloudinary, uploaded straight from the
        # browser with a signature from this server. Format: cloudinary://<api_key>:<api_secret>@<cloud_name>
        # (Cloudinary console > Dashboard > API environment variable). Empty: video links only.
        self.CLOUDINARY_URL: str = os.getenv("CLOUDINARY_URL", "").strip()
        self.CLOUDINARY_FOLDER: str = os.getenv("CLOUDINARY_FOLDER", "welbody").strip().strip("/") or "welbody"
        # PDF and PowerPoint course documents are kept in the database (private to staff).
        self.TRAINING_FILE_MAX_MB: int = int(os.getenv("TRAINING_FILE_MAX_MB", "20"))
        # Reminder this many days before a training course is due.
        self.TRAINING_REMIND_DAYS: int = int(os.getenv("TRAINING_REMIND_DAYS", "7"))

        # Text messages (critical lab results to the doctor, appointment reminders to patients).
        # SMS_PROVIDER: africastalking, twilio, log (record only) or empty (off).
        self.SMS_PROVIDER: str = (os.getenv("SMS_PROVIDER", "").strip().lower()
                                  or ("log" if self.ENVIRONMENT == "test" else ""))
        self.SMS_COUNTRY_CODE: str = os.getenv("SMS_COUNTRY_CODE", "+232").strip()
        self.SMS_SENDER_ID: str = os.getenv("SMS_SENDER_ID", "").strip()
        self.AFRICASTALKING_USERNAME: str = os.getenv("AFRICASTALKING_USERNAME", "").strip()
        self.AFRICASTALKING_API_KEY: str = os.getenv("AFRICASTALKING_API_KEY", "").strip()
        self.TWILIO_ACCOUNT_SID: str = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
        self.TWILIO_AUTH_TOKEN: str = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
        self.TWILIO_FROM: str = os.getenv("TWILIO_FROM", "").strip()
        # Patients get a reminder this many hours before an appointment (0 turns reminders off).
        self.APPOINTMENT_REMINDER_HOURS: int = int(os.getenv("APPOINTMENT_REMINDER_HOURS", "24"))
        # Web Push (alerts while the app is closed). Make keys with: python -m scripts.generate_vapid_keys
        self.VAPID_PUBLIC_KEY: str = os.getenv("VAPID_PUBLIC_KEY", "").strip()
        self.VAPID_PRIVATE_KEY: str = os.getenv("VAPID_PRIVATE_KEY", "").strip()
        self.VAPID_SUBJECT: str = os.getenv("VAPID_SUBJECT", "mailto:support@welbody.app").strip()
        # Support shown in the app (Help page): a WhatsApp number in international format and an email.
        self.SUPPORT_WHATSAPP: str = os.getenv("SUPPORT_WHATSAPP", "").strip()
        self.SUPPORT_EMAIL: str = os.getenv("SUPPORT_EMAIL", "").strip()

        # Monitoring: alert when these are exceeded (counted per window).
        self.ALERT_FAILED_LOGINS: int = int(os.getenv("ALERT_FAILED_LOGINS", "20"))  # per hospital or IP / 15 min
        self.ALERT_SERVER_ERRORS: int = int(os.getenv("ALERT_SERVER_ERRORS", "10"))  # per 5 min
        self.ALERT_EXPORTS_PER_HOUR: int = int(os.getenv("ALERT_EXPORTS_PER_HOUR", "10"))  # per user
        # Optional: alerts and audit events are also POSTed here as JSON (e.g. a Slack/Teams
        # webhook or a log collector), so a copy lives outside this database.
        self.ALERT_WEBHOOK_URL: str = os.getenv("ALERT_WEBHOOK_URL", "").strip()
        self.AUDIT_WEBHOOK_URL: str = os.getenv("AUDIT_WEBHOOK_URL", "").strip()

        self.ALLOWED_ORIGINS: list[str] = [
            o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()
        ]
        # Where people open Welbody (printed as the QR code on certificates, to verify them).
        # Empty: the first ALLOWED_ORIGINS entry.
        self.PUBLIC_APP_URL: str = (os.getenv("PUBLIC_APP_URL", "").strip()
                                    or (self.ALLOWED_ORIGINS[0] if self.ALLOWED_ORIGINS else "")).rstrip("/")
        # This API's own public address, for the logo in emails. Render sets RENDER_EXTERNAL_URL itself.
        self.PUBLIC_API_URL: str = (os.getenv("PUBLIC_API_URL", "").strip()
                                    or os.getenv("RENDER_EXTERNAL_URL", "").strip()).rstrip("/")
        self.LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()
        # API docs expose the full attack surface; off by default in production.
        self.ENABLE_DOCS: bool = _bool("ENABLE_DOCS", self.ENVIRONMENT != "production")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
