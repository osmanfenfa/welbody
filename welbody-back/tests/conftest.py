"""
Test setup and helpers to create hospitals and staff through the public API.

Database:
- Default: a throwaway SQLite file built by the real Alembic migrations.
- PostgreSQL: set TEST_DATABASE_URL to an owner/superuser URL of an EMPTY, disposable
  database. Migrations run as that owner; the app runs as a restricted role
  (welbody_test_app) so row-level security is enforced exactly as in production.
"""
import os
import secrets
import tempfile
from pathlib import Path

from sqlalchemy.engine import make_url

OWNER_URL = os.getenv("TEST_DATABASE_URL")
APP_ROLE, APP_ROLE_PASSWORD = "welbody_test_app", "welbody-test-app-pw"

if OWNER_URL:
    APP_URL = make_url(OWNER_URL).set(username=APP_ROLE, password=APP_ROLE_PASSWORD).render_as_string(hide_password=False)
else:
    _db_file = Path(tempfile.mkdtemp(prefix="welbody-tests-")) / "test.db"
    APP_URL = f"sqlite:///{_db_file.as_posix()}"

os.environ["DATABASE_URL"] = APP_URL
os.environ["JWT_SECRET_KEY"] = secrets.token_urlsafe(48)
os.environ["ENVIRONMENT"] = "test"
os.environ["LOG_LEVEL"] = "WARNING"
# Tests that need them turn these on (see test_security.py); everything else signs in
# with a password only and is never rate limited.
os.environ["ADMIN_MFA_REQUIRED"] = "false"
os.environ["HOSPITAL_APPROVAL_REQUIRED"] = "false"  # test_platform.py turns it on
os.environ["EMAIL_VERIFICATION_REQUIRED"] = "false"  # test_signup_email.py turns it on
os.environ["LOGIN_ATTEMPTS_PER_IP"] = "100000"
os.environ["SIGNUPS_PER_IP_PER_HOUR"] = "100000"
os.environ["FIELD_ENCRYPTION_KEYS"] = "k0bF0n2qk0mQ3gS1Tq6Jb2e3m2nZQ3m6c8q3m3lB9dE="
# Never reach the real outside services from tests, whatever the developer's .env holds
# (load_dotenv does not override what is already set here).
os.environ["SMS_PROVIDER"] = "log"
for _key in ("CLOUDINARY_URL", "VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "AFRICASTALKING_USERNAME", "AFRICASTALKING_API_KEY",
             "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "ALERT_WEBHOOK_URL", "AUDIT_WEBHOOK_URL", "PUBLIC_APP_URL", "BREVO_API_KEY", "EMAIL_FROM"):
    os.environ[_key] = ""

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "correct-horse-battery"
ON_POSTGRES = bool(OWNER_URL)

_GRANTS = f"""
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
    CREATE ROLE {APP_ROLE} LOGIN PASSWORD '{APP_ROLE_PASSWORD}' NOSUPERUSER NOBYPASSRLS;
  END IF;
END $$;
GRANT USAGE ON SCHEMA public TO {APP_ROLE};
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE};
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE};
"""


def _alembic(url: str) -> Config:
    os.environ["DATABASE_URL"] = url  # migrations/env.py reads it
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    return cfg


@pytest.fixture(scope="session")
def owner_engine():
    if not ON_POSTGRES:
        pytest.skip("PostgreSQL only: set TEST_DATABASE_URL")
    engine = create_engine(OWNER_URL)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    if ON_POSTGRES:
        cfg = _alembic(OWNER_URL)
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
        engine = create_engine(OWNER_URL)
        with engine.begin() as conn:
            conn.execute(text(_GRANTS))
        engine.dispose()
    else:
        command.upgrade(_alembic(APP_URL), "head")
    os.environ["DATABASE_URL"] = APP_URL
    yield


@pytest.fixture(scope="session")
def app(migrated_database):
    from app.main import app as fastapi_app
    return fastapi_app


def _seed_lab_catalog(conn) -> None:
    """Put back the shared lab catalog that migration 0004 seeds (TRUNCATE ... CASCADE empties it)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "m0004", BACKEND_ROOT / "migrations" / "versions" / "0004_catalog_feedback_badges.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    from app.models.lab_test_type import LabTestType
    conn.execute(LabTestType.__table__.insert(), [
        {"hospital_id": None, "code": c, "name": n, "category": cat, "specimen": sp, "unit": u,
         "reference_range": ref, "turnaround_hours": h, "is_active": True}
        for c, n, cat, sp, u, ref, h in module.LAB_TESTS
    ])


@pytest.fixture(autouse=True)
def clean_tables(migrated_database):
    yield
    from app.db.base import Base
    from app.models.lab_test_type import LabTestType
    if ON_POSTGRES:
        # As the owner: the app role cannot see (or delete) rows outside a tenant.
        engine = create_engine(OWNER_URL)
        with engine.begin() as conn:
            # audit_logs is append-only (migration 0006); only a test may lift that.
            conn.execute(text("ALTER TABLE audit_logs DISABLE TRIGGER audit_logs_no_truncate"))
            conn.execute(text("TRUNCATE " + ", ".join(Base.metadata.tables) + " CASCADE"))
            conn.execute(text("ALTER TABLE audit_logs ENABLE TRIGGER audit_logs_no_truncate"))
            _seed_lab_catalog(conn)
        engine.dispose()
    else:
        from app.db.session import engine
        # SQLite does not enforce foreign keys here, so delete order does not matter.
        # The shared lab catalog (hospital_id NULL) is reference data: keep it.
        with engine.begin() as conn:
            for table in Base.metadata.tables.values():
                if table is LabTestType.__table__:
                    conn.execute(table.delete().where(table.c.hospital_id.isnot(None)))
                else:
                    conn.execute(table.delete())


@pytest.fixture(autouse=True)
def reset_counters():
    from app.core.rate_limit import limiter
    from app.services import monitor_service
    limiter.reset()
    monitor_service.reset()
    yield


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


def all_routes(app):
    """Every route of the app. Newer FastAPI keeps included routers nested instead
    of copying their routes into app.routes, so walk them."""
    def walk(routes):
        for route in routes:
            if hasattr(route, "original_router"):
                yield from walk(route.original_router.routes)
            else:
                yield route
    routes = list(walk(app.routes))
    assert len(routes) > 50, "route walk found too few routes: the FastAPI internals changed again"
    return routes


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


class Hospital:
    """One tenant: its admin plus helpers to add and log in staff."""

    def __init__(self, client: TestClient, name: str):
        self.client = client
        self.admin_username = f"admin_{secrets.token_hex(4)}"
        r = client.post("/admin/signup", json={
            "hospital_name": name, "username": self.admin_username,
            "password": PASSWORD, "full_name": f"{name} Admin",
        })
        assert r.status_code == 201, r.text
        self.admin_token = r.json()["access_token"]
        self.hospital_id = r.json()["hospital_id"]
        client.cookies.clear()

    @property
    def admin(self) -> dict:
        return auth(self.admin_token)

    def add_staff(self, role: str, full_name: str | None = None) -> dict:
        username = f"{role.lower()}_{secrets.token_hex(4)}"
        r = self.client.post("/admin/users", headers=self.admin, json={
            "username": username, "password": PASSWORD, "role": role, "full_name": full_name or username,
        })
        assert r.status_code == 201, r.text
        return {"username": username, "user_id": r.json()["user_id"]}

    def login(self, username: str, password: str = PASSWORD) -> dict:
        r = self.client.post("/auth/login", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        self.client.cookies.clear()
        return auth(r.json()["access_token"])

    def staff_headers(self, role: str) -> dict:
        return self.login(self.add_staff(role)["username"])

    def register_patient(self, triage_headers: dict, first_name: str = "Aminata") -> str:
        r = self.client.post("/triage/patients/register", headers=triage_headers, json={
            "first_name": first_name, "last_name": "Kamara", "gender": "F",
            "complaints": "fever", "priority": "urgent",
        })
        assert r.status_code == 201, r.text
        return r.json()["patient_id"]


@pytest.fixture
def hospital_a(client) -> Hospital:
    return Hospital(client, "Hospital A")


@pytest.fixture
def hospital_b(client) -> Hospital:
    return Hospital(client, "Hospital B")
