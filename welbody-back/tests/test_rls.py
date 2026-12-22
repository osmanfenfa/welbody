"""
PostgreSQL row-level security: the database itself keeps hospitals apart, even when
application code forgets to filter by hospital. Runs only with TEST_DATABASE_URL.
"""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from tests.conftest import ON_POSTGRES

pytestmark = pytest.mark.skipif(not ON_POSTGRES, reason="PostgreSQL only: set TEST_DATABASE_URL")


@pytest.fixture
def two_hospitals_with_patients(client, hospital_a, hospital_b):
    a = hospital_a.register_patient(hospital_a.staff_headers("TRIAGE"), first_name="Alpha")
    b = hospital_b.register_patient(hospital_b.staff_headers("TRIAGE"), first_name="Bravo")
    return {"a": (hospital_a.hospital_id, a), "b": (hospital_b.hospital_id, b)}


def _session():
    from app.db.session import SessionLocal
    return SessionLocal()


def test_unfiltered_query_only_returns_the_current_hospitals_rows(two_hospitals_with_patients):
    """The exact bug RLS guards against: a query with no hospital filter."""
    from app.db.tenant import set_tenant
    from app.models.patient import Patient

    hid_a, pid_a = two_hospitals_with_patients["a"]
    db = _session()
    try:
        set_tenant(db, hid_a)
        assert [p.patient_id for p in db.query(Patient).all()] == [pid_a]
    finally:
        db.close()


def test_no_tenant_means_no_rows(two_hospitals_with_patients):
    from app.models.patient import Patient
    from app.models.user import User

    db = _session()
    try:
        assert db.query(Patient).count() == 0
        assert db.query(User).count() == 0
    finally:
        db.close()


def test_cannot_write_rows_into_another_hospital(two_hospitals_with_patients):
    from app.db.tenant import set_tenant

    hid_a, _ = two_hospitals_with_patients["a"]
    hid_b, pid_b = two_hospitals_with_patients["b"]
    db = _session()
    try:
        set_tenant(db, hid_a)
        # Updating another hospital's row silently matches nothing...
        changed = db.execute(text("UPDATE patients SET notes = 'tampered' WHERE patient_id = :p"), {"p": pid_b}).rowcount
        assert changed == 0
        # ...and inserting a row labelled with another hospital is refused outright.
        with pytest.raises(ProgrammingError, match="row-level security"):
            db.execute(text(
                "INSERT INTO patients (patient_id, first_name, workflow_status, hospital_id, created_at, updated_at) "
                "VALUES ('PAT-X', 'Mallory', 'registered', :h, now(), now())"
            ), {"h": hid_b})
    finally:
        db.rollback()
        db.close()


def test_tenant_setting_does_not_leak_through_the_connection_pool(two_hospitals_with_patients):
    from app.db.tenant import set_tenant
    from app.models.patient import Patient

    hid_a, _ = two_hospitals_with_patients["a"]
    first = _session()
    set_tenant(first, hid_a)
    assert first.query(Patient).count() == 1
    first.commit()
    first.close()  # connection goes back to the pool

    second = _session()  # likely the same pooled connection
    try:
        assert second.query(Patient).count() == 0
    finally:
        second.close()


def test_setting_survives_commits_within_a_request(two_hospitals_with_patients):
    from app.db.tenant import set_tenant
    from app.models.patient import Patient

    hid_a, _ = two_hospitals_with_patients["a"]
    db = _session()
    try:
        set_tenant(db, hid_a)
        assert db.query(Patient).count() == 1
        db.commit()  # a new transaction starts on the next query
        assert db.query(Patient).count() == 1
    finally:
        db.close()


def test_refresh_tokens_follow_their_users_hospital(client, hospital_a, hospital_b):
    from app.db.tenant import set_tenant
    from app.models.refresh_token import RefreshToken

    db = _session()
    try:
        set_tenant(db, hospital_b.hospital_id)
        users_seen = {t.user_id for t in db.query(RefreshToken).all()}
        me_a = client.get("/auth/me", headers=hospital_a.admin).json()["user_id"]
        me_b = client.get("/auth/me", headers=hospital_b.admin).json()["user_id"]
        assert me_b in users_seen and me_a not in users_seen
    finally:
        db.close()


def test_app_role_is_subject_to_rls(app, owner_engine):
    from app.db.session import engine

    with engine.connect() as conn:
        assert conn.execute(text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")).scalar() is False

    with owner_engine.connect() as conn:
        unprotected = conn.execute(text(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relname <> 'alembic_version' "
            "AND NOT (c.relrowsecurity AND c.relforcerowsecurity)"
        )).scalars().all()
    assert unprotected == [], f"tables without forced RLS: {unprotected}"
