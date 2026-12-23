"""Security hardening: two-step sign-in, per-IP limits, password policy, care-team access and
emergency access, monitoring alerts, encryption at rest, idle timeout, offline-safe retries,
FHIR export, security headers and the append-only audit log."""
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.core.config import settings
from app.services import mfa_service
from tests.conftest import ON_POSTGRES, PASSWORD, auth


def _db():
    """A session that sees every hospital's rows (RLS bypass), like system_access()."""
    from app.db.session import SessionLocal
    db = SessionLocal()
    db.info["rls_bypass"] = True  # read by app/db/tenant.py at the start of each transaction
    return db


# ── Two-step sign-in ───────────────────────────────────────────────────────
def test_totp_matches_rfc_6238_test_vector():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # base32 of "12345678901234567890"
    assert mfa_service.code_at(secret, 59 // 30) == "287082"
    assert mfa_service.code_at(secret, 1111111109 // 30) == "081804"
    assert mfa_service.matching_step(secret, "287082", now=59) == 1
    assert mfa_service.matching_step(secret, "287083", now=59) is None


@pytest.fixture
def mfa_on(monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_MFA_REQUIRED", True)


def _login(client, username, password=PASSWORD):
    return client.post("/auth/login", json={"username": username, "password": password})


def test_admin_must_set_up_two_step_sign_in_then_use_it(client, hospital_a, mfa_on):
    r = _login(client, hospital_a.admin_username)
    assert r.status_code == 428
    detail = r.json()["detail"]
    assert detail["code"] == "mfa_setup_required" and "access_token" not in r.text
    token = detail["mfa_token"]

    setup = client.post("/auth/mfa/setup", json={"mfa_token": token})
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    assert setup.json()["otpauth_uri"].startswith("otpauth://totp/") and setup.json()["qr_svg"].startswith("<svg")

    assert client.post("/auth/mfa/enable", json={"mfa_token": token, "code": "000000"}).status_code == 401
    code = mfa_service.code_at(secret, mfa_service.current_step())
    enabled = client.post("/auth/mfa/enable", json={"mfa_token": token, "code": code})
    assert enabled.status_code == 200, enabled.text
    recovery = enabled.json()["recovery_codes"]
    assert len(recovery) == 10 and enabled.json()["access_token"] and enabled.json()["mfa_enabled"] is True
    client.cookies.clear()

    # Next sign-in: password, then code. The code just used cannot be replayed.
    r = _login(client, hospital_a.admin_username)
    assert r.status_code == 428 and r.json()["detail"]["code"] == "mfa_required"
    token = r.json()["detail"]["mfa_token"]
    assert client.post("/auth/mfa/verify", json={"mfa_token": token, "code": code}).status_code == 401
    # A recovery code works exactly once, and the admin is alerted that one was used.
    ok = client.post("/auth/mfa/verify", json={"mfa_token": token, "code": recovery[0]})
    assert ok.status_code == 200, ok.text
    admin = auth(ok.json()["access_token"])
    client.cookies.clear()
    assert client.post("/auth/mfa/verify", json={"mfa_token": token, "code": recovery[0]}).status_code == 401
    alerts = client.get("/admin/security-alerts", headers=admin).json()["alerts"]
    assert any(a["kind"] == "mfa_recovery_code" for a in alerts)
    assert client.get("/auth/mfa/status", headers=admin).json() == {"enabled": True, "required": True, "recovery_codes_left": 9}

    # The same path through /admin/login, and a forged or expired token is refused.
    assert client.post("/admin/login", json={"username": hospital_a.admin_username, "password": PASSWORD}).status_code == 428
    assert client.post("/auth/mfa/verify", json={"mfa_token": "x" * 40, "code": "123456"}).status_code == 401


def test_wrong_codes_lock_the_account(client, hospital_a, mfa_on, monkeypatch):
    monkeypatch.setattr(settings, "MAX_FAILED_LOGINS", 3)
    token = _login(client, hospital_a.admin_username).json()["detail"]["mfa_token"]
    secret = client.post("/auth/mfa/setup", json={"mfa_token": token}).json()["secret"]
    for _ in range(3):
        assert client.post("/auth/mfa/enable", json={"mfa_token": token, "code": "111111"}).status_code == 401
    code = mfa_service.code_at(secret, mfa_service.current_step())
    assert client.post("/auth/mfa/enable", json={"mfa_token": token, "code": code}).status_code == 429


def test_signup_with_mfa_required_asks_for_setup(client, mfa_on):
    r = client.post("/admin/signup", json={"hospital_name": "Clinic C", "username": "clinic_c_admin", "password": PASSWORD})
    assert r.status_code == 428 and r.json()["detail"]["code"] == "mfa_setup_required"


def test_staff_sign_in_without_second_step(client, hospital_a, mfa_on):
    doctor = hospital_a.add_staff("DOCTOR")
    assert _login(client, doctor["username"]).status_code == 200


# ── Per-IP limits ──────────────────────────────────────────────────────────
def test_sign_in_attempts_are_limited_per_address(client, hospital_a, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_ATTEMPTS_PER_IP", 3)
    for name in ("nobody1", "nobody2", "nobody3"):  # different accounts, same address
        assert _login(client, name, "wrong-password-x").status_code == 401
    r = _login(client, hospital_a.admin_username)  # even the right password
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    assert client.post("/auth/badge-login", json={"token": "x" * 20}).status_code == 429
    assert client.post("/admin/login", json={"username": "a", "password": "b"}).status_code == 429


def test_signups_are_limited_per_address(client, monkeypatch):
    monkeypatch.setattr(settings, "SIGNUPS_PER_IP_PER_HOUR", 1)
    body = {"hospital_name": "Clinic", "password": PASSWORD}
    assert client.post("/admin/signup", json={**body, "username": "first_admin"}).status_code == 201
    assert client.post("/admin/signup", json={**body, "username": "second_admin"}).status_code == 429


# ── Password policy ────────────────────────────────────────────────────────
@pytest.mark.parametrize("password", ["short1", "password123", "Welbody2026", "qwertyuiop", "aaaaaaaaaaaa", "P@ssw0rd!!"])
def test_weak_passwords_are_refused(client, hospital_a, password):
    r = client.post("/admin/users", headers=hospital_a.admin,
                    json={"username": "new_nurse", "password": password, "role": "NURSE"})
    assert r.status_code == 400, password


def test_password_may_not_contain_the_username_or_hospital(client, hospital_a):
    r = client.post("/admin/users", headers=hospital_a.admin,
                    json={"username": "fatmata", "password": "fatmata-likes-mangoes", "role": "NURSE"})
    assert r.status_code == 400 and "username" in r.json()["detail"]
    r = client.post("/admin/signup", json={"hospital_name": "Connaught", "username": "c_admin",
                                           "password": "connaught-hospital-2026"})
    assert r.status_code == 400
    ok = client.post("/admin/users", headers=hospital_a.admin,
                     json={"username": "fatmata", "password": "river-lantern-cassava", "role": "NURSE"})
    assert ok.status_code == 201
    weak = client.put(f"/admin/users/{ok.json()['user_id']}", headers=hospital_a.admin, json={"password": "12345678"})
    assert weak.status_code == 400


# ── Care team and emergency access ─────────────────────────────────────────
@pytest.fixture
def clinic(client, hospital_a):
    triage = hospital_a.staff_headers("TRIAGE")
    a = hospital_a.add_staff("DOCTOR", "Dr Kamara")
    b = hospital_a.add_staff("DOCTOR", "Dr Bangura")
    return {"pid": hospital_a.register_patient(triage), "triage": triage,
            "a": hospital_a.login(a["username"]), "b": hospital_a.login(b["username"]), "admin": hospital_a.admin}


def test_waiting_patient_is_open_to_every_doctor_until_seen(client, clinic):
    pid = clinic["pid"]
    for doc in ("a", "b"):
        assert client.get(f"/doctor/patients/{pid}", headers=clinic[doc]).json()["access"] == "waiting"
    assert client.post(f"/doctor/patients/{pid}/consultations", headers=clinic["a"],
                       json={"diagnosis": "Malaria"}).status_code == 201

    assert client.get(f"/doctor/patients/{pid}", headers=clinic["a"]).json()["access"] == "care_team"
    denied = client.get(f"/doctor/patients/{pid}", headers=clinic["b"])
    assert denied.status_code == 403 and denied.json()["detail"]["code"] == "care_team_only"
    for path in ("consultations", "lab-results", "prescriptions", "report"):
        assert client.get(f"/doctor/patients/{pid}/{path}", headers=clinic["b"]).status_code == 403, path
    assert client.get(f"/triage/patients/{pid}", headers=clinic["b"]).status_code == 403
    assert client.get(f"/fhir/Patient/{pid}/$everything", headers=clinic["b"]).status_code == 403

    # Dr B's list: not there; a search finds the name only.
    assert client.get("/doctor/patients", headers=clinic["b"]).json()["total"] == 0
    assert client.get("/triage/patients", headers=clinic["b"]).json()["total"] == 0
    found = client.get("/doctor/patients", headers=clinic["b"], params={"q": "Aminata"}).json()["patients"]
    assert found[0]["access"] == "restricted" and "latest_triage" not in found[0] and "phone" not in found[0]
    # Triage still sees everyone.
    assert client.get("/triage/patients", headers=clinic["triage"]).json()["total"] == 1


def test_emergency_access_is_audited_alerted_and_reviewed(client, clinic):
    pid = clinic["pid"]
    client.post(f"/doctor/patients/{pid}/consultations", headers=clinic["a"], json={"diagnosis": "Malaria"})
    url = f"/doctor/patients/{pid}/emergency-access"
    assert client.post(url, headers=clinic["b"], json={"reason": "urgent"}).status_code == 422  # too short
    r = client.post(url, headers=clinic["b"], json={"reason": "Unconscious in A&E, need allergies now"})
    assert r.status_code == 201
    record = client.get(f"/doctor/patients/{pid}", headers=clinic["b"]).json()
    assert record["access"] == "emergency" and record["emergency_access_until"]

    admin = clinic["admin"]
    alerts = client.get("/admin/security-alerts", headers=admin).json()
    assert alerts["open"] >= 1 and any(a["kind"] == "break_glass" for a in alerts["alerts"])
    grants = client.get("/admin/emergency-access", headers=admin, params={"pending_only": True}).json()
    assert grants["pending"] == 1 and grants["grants"][0]["reason"].startswith("Unconscious")
    assert grants["grants"][0]["patient_name"] == "Aminata Kamara"
    logs = client.get("/admin/audit-logs", headers=admin, params={"patient_id": pid}).json()["logs"]
    assert any(log["event_type"] == "BREAK_GLASS" for log in logs)
    # Who viewed the record: Dr B's reads are there, tied to the patient.
    assert any(log["event_type"] == "PHI_ACCESS" and log["patient_id"] == pid for log in logs)

    gid = grants["grants"][0]["id"]
    assert client.put(f"/admin/emergency-access/{gid}/review", headers=clinic["b"], json={}).status_code == 403
    reviewed = client.put(f"/admin/emergency-access/{gid}/review", headers=admin, params={"end_now": True},
                          json={"note": "Checked with A&E"})
    assert reviewed.status_code == 200 and reviewed.json()["active"] is False
    assert client.get(f"/doctor/patients/{pid}", headers=clinic["b"]).status_code == 403

    alert_id = alerts["alerts"][0]["id"]
    assert client.put(f"/admin/security-alerts/{alert_id}/acknowledge", headers=admin).json()["acknowledged_by"]


def test_hospital_wide_scope_opens_every_record(client, clinic, monkeypatch):
    client.post(f"/doctor/patients/{clinic['pid']}/consultations", headers=clinic["a"], json={"diagnosis": "x"})
    monkeypatch.setattr(settings, "DOCTOR_ACCESS_SCOPE", "hospital")
    assert client.get(f"/doctor/patients/{clinic['pid']}", headers=clinic["b"]).status_code == 200


# ── Monitoring ─────────────────────────────────────────────────────────────
def test_failed_sign_in_spike_alerts_the_hospital_admin(client, hospital_a, monkeypatch):
    monkeypatch.setattr(settings, "ALERT_FAILED_LOGINS", 3)
    nurse = hospital_a.add_staff("NURSE")
    for _ in range(5):
        _login(client, nurse["username"], "wrong-password-x")
    alerts = client.get("/admin/security-alerts", headers=hospital_a.admin).json()["alerts"]
    assert [a["kind"] for a in alerts].count("failed_logins") == 1  # one alert, not one per attempt


def test_bulk_export_alerts(client, hospital_a, monkeypatch):
    monkeypatch.setattr(settings, "ALERT_EXPORTS_PER_HOUR", 2)
    for _ in range(3):
        assert client.get("/admin/export", headers=hospital_a.admin, params={"format": "csv", "datasets": "patients"}).status_code == 200
    alerts = client.get("/admin/security-alerts", headers=hospital_a.admin).json()["alerts"]
    assert any(a["kind"] == "bulk_export" and a["severity"] == "critical" for a in alerts)


def test_other_hospital_does_not_see_my_alerts(client, hospital_a, hospital_b, monkeypatch):
    monkeypatch.setattr(settings, "ALERT_EXPORTS_PER_HOUR", 1)
    for _ in range(2):
        client.get("/admin/export", headers=hospital_a.admin, params={"format": "csv", "datasets": "patients"})
    assert client.get("/admin/security-alerts", headers=hospital_b.admin).json()["total"] == 0


# ── Encryption at rest ─────────────────────────────────────────────────────
def test_diagnosis_and_results_are_encrypted_in_the_database(client, clinic):
    pid = clinic["pid"]
    r = client.post(f"/doctor/patients/{pid}/consultations", headers=clinic["a"],
                    json={"diagnosis": "HIV positive, start ART", "care_notes": "Counselled"})
    assert r.status_code == 201 and r.json()["diagnosis"] == "HIV positive, start ART"
    db = _db()
    try:
        raw = db.execute(text("SELECT diagnosis, care_notes FROM consultations")).one()
        allergies = db.execute(text("SELECT notes FROM patients")).scalar()
    finally:
        db.close()
    assert raw[0].startswith("enc1:") and "HIV" not in raw[0] and raw[1].startswith("enc1:")
    assert allergies is None or allergies.startswith("enc1:")
    listed = client.get(f"/doctor/patients/{pid}/consultations", headers=clinic["a"]).json()
    assert listed[0]["diagnosis"] == "HIV positive, start ART"


def test_old_plaintext_rows_still_read_and_crypto_roundtrip():
    from app.core import crypto
    assert crypto.decrypt("written before encryption") == "written before encryption"
    token = crypto.encrypt("Hb 9.1")
    assert token.startswith("enc1:") and crypto.decrypt(token) == "Hb 9.1"
    assert crypto.encrypt(token) == token  # never double-encrypted
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt("enc1:not-a-real-token")


# ── Idle timeout ───────────────────────────────────────────────────────────
def test_session_left_idle_cannot_be_renewed(client, hospital_a):
    from app.models.refresh_token import RefreshToken
    from app.services.auth_service import utcnow

    nurse = hospital_a.add_staff("NURSE")
    assert _login(client, nurse["username"]).json()["idle_timeout_minutes"] == settings.IDLE_TIMEOUT_MINUTES
    assert client.post("/auth/refresh").status_code == 200  # active: renewed
    db = _db()
    try:
        idle = timedelta(minutes=settings.IDLE_TIMEOUT_MINUTES + settings.ACCESS_TOKEN_EXPIRE_MINUTES + 1)
        db.query(RefreshToken).update({RefreshToken.created_at: utcnow() - idle})
        db.commit()
    finally:
        db.close()
    assert client.post("/auth/refresh").status_code == 401


# ── Offline-safe retries ───────────────────────────────────────────────────
def test_resent_registration_creates_one_patient(client, hospital_a):
    triage = hospital_a.staff_headers("TRIAGE")
    body = {"first_name": "Isatu", "last_name": "Conteh", "gender": "F", "priority": "routine"}
    key = {"Idempotency-Key": "offline-7f3c9a21-0001"}
    first = client.post("/triage/patients/register", headers={**triage, **key}, json=body)
    again = client.post("/triage/patients/register", headers={**triage, **key}, json=body)
    assert first.status_code == again.status_code == 201
    assert first.json()["patient_id"] == again.json()["patient_id"] and again.headers["Idempotent-Replay"] == "true"
    assert client.get("/triage/patients", headers=triage).json()["total"] == 1
    other = client.post("/triage/patients/register", headers={**triage, "Idempotency-Key": "offline-7f3c9a21-0002"}, json=body)
    assert other.json()["patient_id"] != first.json()["patient_id"]
    assert client.post("/triage/patients/register", headers={**triage, "Idempotency-Key": "bad key!"}, json=body).status_code == 400


def test_resent_dispense_is_applied_once(client, hospital_a, clinic):
    pharm = hospital_a.staff_headers("PHARMACIST")
    rx = client.post(f"/doctor/patients/{clinic['pid']}/prescriptions", headers=clinic["a"],
                     json={"medication_name": "Paracetamol", "dose": "500mg", "total_quantity": "10"}).json()
    client.post("/pharmacy/drugs", headers=pharm, json={"name": "Paracetamol", "quantity_in_stock": 50})
    key = {**pharm, "Idempotency-Key": "dispense-0b1c2d3e"}
    url = f"/pharmacy/prescriptions/{rx['prescription_id']}/dispense"
    assert client.post(url, headers=key).status_code == 200
    assert client.post(url, headers=key).status_code == 200
    stock = client.get("/pharmacy/drugs", headers=pharm).json()[0]["quantity_in_stock"]
    assert stock == 40


# ── FHIR ───────────────────────────────────────────────────────────────────
def test_fhir_everything_bundle(client, hospital_a, clinic):
    pid = clinic["pid"]
    doc = clinic["a"]
    client.post(f"/doctor/patients/{pid}/consultations", headers=doc, json={"diagnosis": "Malaria", "chief_complaint": "Fever"})
    catalog = {t["code"]: t["id"] for t in client.get("/lab-catalog", headers=doc).json()["tests"]}
    req = client.post(f"/doctor/patients/{pid}/lab-requests/batch", headers=doc, json={"test_type_ids": [catalog["MPRDT"]]}).json()[0]
    tech = hospital_a.staff_headers("LAB_TECHNICIAN")
    client.put(f"/lab-technician/requests/{req['request_id']}/start", headers=tech)
    client.post("/lab-technician/results", headers=tech, json={"request_id": req["request_id"], "result_data": "Positive", "abnormal_flag": "Abnormal"})
    client.post(f"/doctor/patients/{pid}/prescriptions", headers=doc, json={"medication_name": "Artemether", "dose": "80mg", "total_quantity": "6"})

    r = client.get(f"/fhir/Patient/{pid}/$everything", headers=doc)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/fhir+json")
    bundle = r.json()
    assert bundle["resourceType"] == "Bundle" and bundle["type"] == "collection"
    kinds = [e["resource"]["resourceType"] for e in bundle["entry"]]
    for kind in ("Patient", "Encounter", "Condition", "ServiceRequest", "Observation", "MedicationRequest"):
        assert kind in kinds, kind
    patient = bundle["entry"][0]["resource"]
    assert patient["identifier"][0]["value"] == pid and patient["gender"] == "female"
    lab = next(e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == "Observation"
               and e["resource"]["category"][0]["coding"][0]["code"] == "laboratory")
    assert lab["valueString"] == "Positive" and lab["interpretation"][0]["coding"][0]["code"] == "A"
    assert all(v not in (None, "", [], {}) for e in bundle["entry"] for v in e["resource"].values())

    search = client.get("/fhir/Patient", headers=doc, params={"identifier": pid}).json()
    assert search["type"] == "searchset" and search["total"] == 1
    assert client.get("/fhir/metadata", headers=doc).json()["fhirVersion"] == "4.0.1"
    assert client.get(f"/fhir/Patient/{pid}", headers=clinic["triage"]).status_code == 403
    assert client.get(f"/fhir/Patient/{pid}/$everything", headers=clinic["admin"]).status_code == 200
    logs = client.get("/admin/audit-logs", headers=clinic["admin"], params={"event_type": "FHIR_EXPORT"}).json()["logs"]
    assert logs[0]["patient_id"] == pid


# ── Headers ────────────────────────────────────────────────────────────────
def test_security_headers(client, hospital_a):
    r = client.get("/auth/me", headers=hospital_a.admin)
    for name in ("Content-Security-Policy", "X-Frame-Options", "Referrer-Policy", "X-Content-Type-Options",
                 "Permissions-Policy", "Cache-Control"):
        assert name in r.headers, name
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]


# ── Append-only audit log (PostgreSQL) ─────────────────────────────────────
@pytest.mark.skipif(not ON_POSTGRES, reason="PostgreSQL only: set TEST_DATABASE_URL")
def test_audit_log_cannot_be_changed_or_deleted(client, hospital_a, owner_engine):
    from sqlalchemy.exc import DBAPIError
    client.get("/doctor/patients", headers=hospital_a.staff_headers("DOCTOR"))
    db = _db()
    try:
        assert db.execute(text("SELECT count(*) FROM audit_logs")).scalar() > 0
        for sql in ("UPDATE audit_logs SET details = 'x'", "DELETE FROM audit_logs", "TRUNCATE audit_logs"):
            with pytest.raises(DBAPIError):
                db.execute(text(sql))
            db.rollback()
            db.execute(text("SET LOCAL app.rls_bypass = 'on'"))
    finally:
        db.close()
    # Not even the owner.
    with owner_engine.connect() as conn:
        with pytest.raises(DBAPIError):
            conn.execute(text("DELETE FROM audit_logs"))
