"""The Super Admin: approval, status changes, feature switches, and what that account cannot reach."""
import secrets
import uuid

import pytest
from sqlalchemy import text

from app.core import features
from app.core.config import settings
from app.services import mfa_service
from scripts.create_super_admin import create
from tests.conftest import ON_POSTGRES, PASSWORD, all_routes, auth


def _sign_in(client, username):
    r = client.post("/auth/login", json={"username": username, "password": PASSWORD})
    assert r.status_code == 428 and r.json()["detail"]["code"] == "mfa_setup_required", r.text
    token = r.json()["detail"]["mfa_token"]
    secret = client.post("/auth/mfa/setup", json={"mfa_token": token}).json()["secret"]
    code = mfa_service.code_at(secret, mfa_service.current_step())
    r = client.post("/auth/mfa/enable", json={"mfa_token": token, "code": code})
    assert r.status_code == 200, r.text
    client.cookies.clear()
    return r.json()


@pytest.fixture
def root(client):
    username = f"root_{secrets.token_hex(4)}"
    create(username, PASSWORD)
    return auth(_sign_in(client, username)["access_token"])


def _status(client, root, hospital_id, action, reason=None):
    return client.post(f"/platform/hospitals/{hospital_id}/status", headers=root, json={"action": action, "reason": reason})


def _features(client, root, hospital_id, *off):
    r = client.put(f"/platform/hospitals/{hospital_id}/features", headers=root, json={"disabled": list(off)})
    assert r.status_code == 200, r.text
    return r.json()


def _signup(client, name="New Clinic"):
    username = f"adm_{secrets.token_hex(4)}"
    return username, client.post("/admin/signup", json={
        "hospital_name": name, "username": username, "password": PASSWORD, "full_name": "Ada Min"})


def test_two_step_is_always_required_and_no_page_creates_one(client, hospital_a):
    username = f"root_{secrets.token_hex(4)}"
    create(username, PASSWORD)
    body = _sign_in(client, username)  # ADMIN_MFA_REQUIRED is off in tests: still asked
    assert body["role"] == "SUPER_ADMIN" and body["hospital_id"] is None
    r = client.post("/auth/login", json={"username": username, "password": PASSWORD})
    assert r.status_code == 428 and r.json()["detail"]["code"] == "mfa_required"
    with pytest.raises(ValueError):
        create(username, PASSWORD)
    with pytest.raises(ValueError):
        create("someone_else", "password123")
    r = client.post("/admin/users", headers=hospital_a.admin, json={
        "username": "sneaky", "password": PASSWORD, "role": "SUPER_ADMIN", "full_name": "Sneaky"})
    assert r.status_code == 400
    assert "SUPER_ADMIN" not in client.get("/admin/roles/permissions", headers=hospital_a.admin).text


def test_new_hospital_waits_for_approval(client, root, monkeypatch):
    monkeypatch.setattr(settings, "HOSPITAL_APPROVAL_REQUIRED", True)
    username, r = _signup(client)
    assert r.status_code == 202 and r.json()["status"] == "pending" and "access_token" not in r.text
    r = client.post("/auth/login", json={"username": username, "password": PASSWORD})
    assert r.status_code == 403 and "waiting for approval" in r.json()["detail"]
    # Someone without the password learns nothing about the hospital.
    assert client.post("/auth/login", json={"username": username, "password": "wrong-password"}).status_code == 401

    waiting = client.get("/platform/hospitals?status=pending", headers=root).json()
    assert waiting["total"] == 1
    hid = waiting["hospitals"][0]["hospital_id"]
    assert waiting["hospitals"][0]["actions"] == ["approve", "reject"]
    assert _status(client, root, hid, "reject").status_code == 422  # a reason is needed
    assert _status(client, root, hid, "reject", "Not a hospital").status_code == 200
    r = client.post("/auth/login", json={"username": username, "password": PASSWORD})
    assert "not approved" in r.json()["detail"] and "Not a hospital" in r.json()["detail"]
    assert _status(client, root, hid, "approve").json()["status"] == "active"
    assert client.post("/auth/login", json={"username": username, "password": PASSWORD}).status_code == 200


@pytest.mark.parametrize("action,becomes", [("suspend", "suspended"), ("deactivate", "deactivated")])
def test_stopping_a_hospital_works_at_once_and_only_for_it(client, root, hospital_a, hospital_b, action, becomes):
    nurse = hospital_a.add_staff("NURSE")["username"]
    headers = hospital_a.login(nurse)
    client.cookies.clear()
    r = client.post("/auth/login", json={"username": nurse, "password": PASSWORD})
    cookies = dict(client.cookies)
    client.cookies.clear()

    assert _status(client, root, hospital_a.hospital_id, action).status_code == 422
    assert _status(client, root, hospital_a.hospital_id, action, "Unpaid").json()["status"] == becomes
    assert client.get("/auth/me", headers=headers).status_code == 401
    assert client.get("/auth/me", headers=hospital_a.admin).status_code == 401
    client.cookies.update(cookies)
    assert client.post("/auth/refresh").status_code == 401
    client.cookies.clear()
    r = client.post("/auth/login", json={"username": nurse, "password": PASSWORD})
    assert r.status_code == 403 and "Unpaid" in r.json()["detail"]
    assert client.get("/auth/me", headers=hospital_b.admin).status_code == 200

    assert _status(client, root, hospital_a.hospital_id, "approve").status_code == 409
    assert _status(client, root, hospital_a.hospital_id, "reactivate").json()["status"] == "active"
    hospital_a.login(nurse)


def test_edit_details_history_and_activity(client, root, hospital_a):
    url = f"/platform/hospitals/{hospital_a.hospital_id}"
    r = client.put(url, headers=root, json={"name": "Bo Government Hospital", "address": "Bo", "phone": "", "email": "bo@example.com"})
    assert r.status_code == 200 and r.json()["name"] == "Bo Government Hospital" and r.json()["phone"] is None
    assert client.put(url, headers=root, json={"name": " "}).status_code == 422
    assert client.get("/platform/hospitals/HOSP-NONE", headers=root).status_code == 404
    found = client.get("/platform/hospitals?search=bo gov", headers=root).json()
    assert [h["hospital_id"] for h in found["hospitals"]] == [hospital_a.hospital_id]
    assert found["hospitals"][0]["accounts"] == 1 and found["hospitals"][0]["last_sign_in"] is not None
    assert client.get("/platform/hospitals?search=%25", headers=root).json()["total"] == 0  # % is not a wildcard

    detail = client.get(url, headers=root).json()
    assert detail["admins"][0]["username"] == hospital_a.admin_username
    assert detail["accounts_by_role"] == {"ADMIN": 1}
    assert detail["history"][0]["event_type"] == "PLATFORM_HOSPITAL_EDITED"
    top = client.get("/platform/activity", headers=root).json()["activity"][0]
    assert top["hospital_name"] == "Bo Government Hospital"
    assert client.get("/platform/summary", headers=root).json()["by_status"]["active"] == 1
    # The hospital's own admin sees what was done to it.
    assert "PLATFORM_HOSPITAL_EDITED" in client.get("/admin/audit-logs", headers=hospital_a.admin).text


SAMPLE = {
    "appointments": "/appointments/today", "lab": "/lab-technician/tests", "pharmacy": "/pharmacy/prescriptions",
    "wards": "/wards", "rota": "/rota", "tasks": "/tasks", "announcements": "/announcements", "training": "/training/courses",
    "credentials": "/credentials", "free_care": "/free-care", "equipment": "/equipment", "id_cards": "/admin/badges",
    "feedback": "/feedback", "data_export": "/admin/export",
}


def test_every_feature_owns_real_paths_and_core_paths_never_close(app):
    every = [f.key for f in features.FEATURES]
    paths = [(r.path, m) for r in all_routes(app) for m in getattr(r, "methods", None) or ()]
    assert set(SAMPLE) == {f.key for f in features.FEATURES if f.pattern}
    for key in SAMPLE:
        assert any(features.blocked_by(p, m, [key]) for p, m in paths), key
    open_paths = {p for p, m in paths if not features.blocked_by(p, m, every)}
    for core in ("/triage/patients/register", "/auth/me", "/admin/users", "/admin/audit-logs",
                 "/pharmacy/formulary", "/doctor/patients/{patient_id}/prescriptions", "/platform/hospitals"):
        assert core in open_paths, core


def test_switched_off_feature_is_refused_for_that_hospital_only(client, root, hospital_a, hospital_b):
    username = hospital_a.add_staff("DOCTOR")["username"]
    doctor = hospital_a.login(username)
    assert client.get("/announcements", headers=doctor).status_code == 200
    assert _features(client, root, hospital_a.hospital_id, "announcements", "lab")["disabled_features"] == ["lab", "announcements"]
    r = client.get("/announcements", headers=doctor)
    assert r.status_code == 403 and "switched off" in r.json()["detail"]
    r = client.post("/doctor/patients/PAT-1/lab-requests", headers=doctor, json={"test_type": "FBC"})
    assert r.status_code == 403 and "Laboratory" in r.json()["detail"]
    assert "switched off" not in client.get("/doctor/patients/PAT-1/lab-results", headers=doctor).text
    assert client.get("/announcements", headers=hospital_b.admin).status_code == 200
    r = client.post("/auth/login", json={"username": username, "password": PASSWORD})  # the app hides those pages
    assert r.json()["disabled_features"] == ["lab", "announcements"] and r.json()["hospital_name"] == "Hospital A"
    client.cookies.clear()
    assert _features(client, root, hospital_a.hospital_id)["disabled_features"] == []
    assert client.get("/announcements", headers=doctor).status_code == 200
    r = client.put(f"/platform/hospitals/{hospital_a.hospital_id}/features", headers=root, json={"disabled": ["patients"]})
    assert r.status_code == 422


def test_sms_switched_off_sends_nothing(client, root, hospital_a):
    from app.db.session import SessionLocal
    from app.db.tenant import set_tenant
    from app.services import sms_service

    def send():
        db = SessionLocal()
        try:
            set_tenant(db, hospital_a.hospital_id)
            return sms_service.queue(db, hospital_a.hospital_id, "076123456", "Hello", "test", dedupe=uuid.uuid4().hex)
        finally:
            db.rollback()
            db.close()
    assert send() is not None
    _features(client, root, hospital_a.hospital_id, "sms")
    assert send() is None


def test_roles_do_not_cross(client, root, app, hospital_a):
    doctor = hospital_a.staff_headers("DOCTOR")
    for who in (hospital_a.admin, doctor):
        assert client.get("/platform/hospitals", headers=who).status_code == 403
        assert _status(client, who, hospital_a.hospital_id, "deactivate", "x").status_code == 403
    # Patient and hospital pages all refuse the Super Admin.
    for path in ("/triage/patients", "/admin/users", "/admin/audit-logs", "/admin/patients", "/doctor/patients"):
        assert client.get(path, headers=root).status_code in (403, 404, 405), path


@pytest.mark.skipif(not ON_POSTGRES, reason="PostgreSQL only: set TEST_DATABASE_URL")
def test_database_hides_everything_else_from_the_super_admin(client, root, hospital_a):
    from sqlalchemy.exc import ProgrammingError

    from app.db.base import Base
    from app.db.session import SessionLocal
    from app.db.tenant import set_platform, set_tenant
    hospital_a.register_patient(hospital_a.staff_headers("TRIAGE"))
    db = SessionLocal()
    try:
        set_platform(db)
        visible = {t for t in Base.metadata.tables if db.execute(text(f"SELECT count(*) FROM {t}")).scalar()}
        assert visible <= {"hospitals", "users", "audit_logs", "lab_test_types"}
        assert {"hospitals", "users"} <= visible
        # A rule that looks up users or hospitals would open its table to the Super Admin.
        lookups = {t for (t,) in db.execute(text("SELECT tablename FROM pg_policies WHERE qual ILIKE '%select%from%'"))}
        assert lookups == {"refresh_tokens"}
        kinds = {e for (e,) in db.execute(text("SELECT DISTINCT event_type FROM audit_logs"))}
        assert all(k.startswith("PLATFORM_") or k in ("LOGIN", "ADMIN_LOGIN", "BADGE_LOGIN") for k in kinds), kinds
        assert db.execute(text("UPDATE users SET role = 'ADMIN'")).rowcount == 0
        assert db.execute(text("DELETE FROM hospitals")).rowcount == 0
        with pytest.raises(ProgrammingError):
            db.execute(text("INSERT INTO audit_logs (event_type, hospital_id) VALUES ('LOGIN', :h)"), {"h": hospital_a.hospital_id})
        db.rollback()
        set_tenant(db, "HOSP-OTHER")  # the setting does not stay behind
        assert db.execute(text("SELECT count(*) FROM hospitals")).scalar() == 0
    finally:
        db.close()
