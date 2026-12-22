"""
Tenant context for PostgreSQL row-level security (RLS).

Every tenanted table has a policy that only exposes rows whose hospital_id equals
the transaction setting `app.hospital_id` (see migration 0003). This module keeps
that setting in step with the SQLAlchemy session:

- `set_tenant(db, hospital_id)` scopes the session to one hospital.
- `system_access(db)` lifts the restriction for a block, for the few flows that run
  before the hospital is known (login, token refresh, signup) or that need
  hospital-wide uniqueness (ID generation). Keep these blocks small.

The values are stored on the session and applied with `set_config(..., is_local => true)`
at the start of every transaction, so they end with the transaction and can never leak
to another request through the connection pool. With no tenant set, policies match
nothing: forgetting to set it fails closed.

On databases without RLS (SQLite in tests) this is a no-op; the application's own
hospital filters still apply everywhere.
"""
from contextlib import contextmanager
from typing import Iterator, Optional

from sqlalchemy import event, text
from sqlalchemy.orm import Session

_TENANT = "rls_hospital_id"
_BYPASS = "rls_bypass"
_APPLY_SQL = text(
    "SELECT set_config('app.hospital_id', :hospital_id, true), set_config('app.rls_bypass', :bypass, true)"
)


def _params(db: Session) -> dict:
    return {
        "hospital_id": db.info.get(_TENANT) or "",
        "bypass": "on" if db.info.get(_BYPASS) else "off",
    }


def _apply_now(db: Session) -> None:
    """Re-apply inside an already-open transaction (the hook covers new ones)."""
    if db.in_transaction():
        conn = db.connection()
        if conn.dialect.name == "postgresql":
            conn.execute(_APPLY_SQL, _params(db))


@event.listens_for(Session, "after_begin")
def _apply_on_begin(session: Session, transaction, connection) -> None:
    if connection.dialect.name == "postgresql":
        connection.execute(_APPLY_SQL, _params(session))


def set_tenant(db: Session, hospital_id: Optional[str]) -> None:
    db.info[_TENANT] = hospital_id or ""
    db.info[_BYPASS] = False
    _apply_now(db)


@contextmanager
def system_access(db: Session) -> Iterator[Session]:
    previous = db.info.get(_BYPASS, False)
    db.info[_BYPASS] = True
    _apply_now(db)
    try:
        yield db
    finally:
        db.info[_BYPASS] = previous
        _apply_now(db)
