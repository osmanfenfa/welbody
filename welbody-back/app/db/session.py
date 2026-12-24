from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

_sqlite = settings.DATABASE_URL.startswith("sqlite")


def _engine(pool_size: int, max_overflow: int):
    if _sqlite:
        return create_engine(settings.DATABASE_URL, connect_args={"check_same_thread": False})
    return create_engine(settings.DATABASE_URL, pool_pre_ping=True, pool_size=pool_size,
                         max_overflow=max_overflow, pool_timeout=settings.DB_POOL_TIMEOUT)


engine = _engine(settings.DB_POOL_SIZE, settings.DB_MAX_OVERFLOW)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Audit and alert writes made around a request (by the middleware, after the endpoint ran)
# get their own pool. With one shared pool, a burst of requests could each hold a
# connection while waiting for a second one to write their audit record: nothing frees,
# and every request hangs until the pool timeout.
audit_engine = engine if _sqlite else _engine(settings.DB_AUDIT_POOL_SIZE, settings.DB_AUDIT_POOL_SIZE)
AuditSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=audit_engine)


def get_db():
    """Dependency generator for FastAPI endpoints."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
