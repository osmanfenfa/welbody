"""
Startup database check.

The schema is owned by Alembic (`alembic upgrade head`). The app never creates or
alters tables itself; it refuses to start if the database is unreachable or its
schema is not at the latest migration.
"""
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.core.config import settings
from app.core.logging import get_logger
from app.db.session import engine

logger = get_logger(__name__)
_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


class DatabaseNotReady(RuntimeError):
    pass


def check_database() -> None:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            current = MigrationContext.configure(conn).get_current_heads()
            bypasses_rls = False
            if conn.dialect.name == "postgresql":
                bypasses_rls = conn.execute(text(
                    "SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user"
                )).scalar()
    except Exception as exc:  # pragma: no cover - depends on infrastructure
        raise DatabaseNotReady(f"Cannot connect to the database: {exc.__class__.__name__}") from exc

    if bypasses_rls:
        message = (
            "The database role is a superuser or has BYPASSRLS, so row-level security "
            "(hospital isolation in the database) is NOT enforced. Connect as a normal role; "
            "see README, 'Row-level security'."
        )
        if settings.ENVIRONMENT == "production":
            raise DatabaseNotReady(message)
        logger.warning(message)

    cfg = Config(str(_ALEMBIC_INI))
    cfg.set_main_option("script_location", str(_ALEMBIC_INI.parent / "migrations"))
    expected = set(ScriptDirectory.from_config(cfg).get_heads())
    if set(current) != expected:
        raise DatabaseNotReady(
            f"Database schema is at {sorted(current) or 'nothing'}, expected {sorted(expected)}. "
            "Run: alembic upgrade head"
        )
    logger.info("database ready", extra={"schema_revision": sorted(current)})
