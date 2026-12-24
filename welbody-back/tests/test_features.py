"""Booking, care-team assignment, lab catalog, pharmacy queue, feedback, reports, ID cards, analytics, export."""
import csv
import io
import zipfile
from datetime import datetime, timedelta, timezone

import pytest
from openpyxl import load_workbook

from app.services import badge_service
from tests.conftest import PASSWORD


@pytest.fixture
def ward(client, hospital_a):
    triage = hospital_a.staff_headers("TRIAGE")
    doctor = hospital_a.add_staff("DOCTOR", "Dr Sesay")
    nurse = hospital_a.add_staff("NURSE", "Nurse Bangura")
    surgeon = hospital_a.add_staff("SURGEON", "Mr Conteh")
    return {
        "patient_id": hospital_a.register_patient(triage),
        "triage": triage,
        "doctor": hospital_a.login(doctor["username"]), "doctor_id": doctor["user_id"],
        "nurse": nurse, "nurse_headers": hospital_a.login(nurse["username"]),
        "surgeon": surgeon,
        "admin": hospital_a.admin,
    }


def _future(hours=24):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).replace(minute=0, second=0, microsecond=0)


# ── Directory and booking ───────────────────────────────────────────────────
def test_booking_form_pickers_work_for_every_booking_role(client, ward):
    for who in ("triage", "doctor", "admin"):
        staff = client.get("/directory/staff", headers=ward[who], params={"role": "DOCTOR"})
        assert staff.status_code == 200, who
        assert [s["name"] for s in staff.json()["staff"]] == ["Dr Sesay"]
        patients = client.get("/directory/patients", headers=ward[who])
        assert patients.status_code == 200 and patients.json()["patients"][0]["patient_id"] == ward["patient_id"]
    # A directory entry never carries contact details.
    assert "email" not in client.get("/directory/staff", headers=ward["triage"]).json()["staff"][0]


def test_triage_books_with_browser_utc_time_and_overlaps_are_refused(client, ward):
    when = _future()
    body = {"patient_id": ward["patient_id"], "doctor_id": ward["doctor_id"],
            "scheduled_date": when.isoformat().replace("+00:00", "Z"), "duration_minutes": 60}
    r = client.post("/appointments", headers=ward["triage"], json=body)
    assert r.status_code == 201, r.text
    assert r.json()["patient_name"] == "Aminata Kamara" and r.json()["doctor_name"] == "Dr Sesay"

    overlap = {**body, "scheduled_date": (when + timedelta(minutes=45)).isoformat()}
    assert client.post("/appointments", headers=ward["admin"], json=overlap).status_code == 409
    after = {**body, "scheduled_date": (when + timedelta(minutes=60)).isoformat()}
    assert client.post("/appointments", headers=ward["admin"], json=after).status_code == 201


# ── Assignments ─────────────────────────────────────────────────────────────
def test_admin_and_doctor_assign_nurses_and_surgeons(client, ward):
    pid = ward["patient_id"]
    r = client.post("/care-assignments", headers=ward["admin"], json={
        "patient_id": pid, "staff_id": ward["nurse"]["user_id"], "task_description": "4-hourly vitals"})
    assert r.status_code == 201, r.text
    assert r.json()["staff_role"] == "nurse" and r.json()["staff_name"] == "Nurse Bangura"

    r = client.post(f"/doctor/patients/{pid}/assignments", headers=ward["doctor"],
                    json={"staff_id": ward["surgeon"]["user_id"], "staff_role": "surgeon"})
    assert r.status_code == 201, r.text

    listed = client.get("/care-assignments", headers=ward["admin"], params={"patient_id": pid}).json()
    assert listed["total"] == 2 and listed["assignments"][0]["patient_name"] == "Aminata Kamara"
    assert client.get("/nursing/my-assignments", headers=ward["nurse_headers"]).json()["total"] == 1

    # Same person twice while active: refused.
    again = client.post("/care-assignments", headers=ward["doctor"], json={"patient_id": pid, "staff_id": ward["nurse"]["user_id"]})
    assert again.status_code == 409


def test_only_admin_and_doctor_can_assign_and_only_nurses_or_surgeons_can_be_assigned(client, hospital_a, ward):
    body = {"patient_id": ward["patient_id"], "staff_id": ward["nurse"]["user_id"]}
    assert client.post("/care-assignments", headers=ward["triage"], json=body).status_code == 403
    assert client.post("/care-assignments", headers=hospital_a.staff_headers("ATTENDING_DOCTOR"), json=body).status_code == 403
    assert client.post("/care-assignments", headers=ward["nurse_headers"], json=body).status_code == 403
    pharmacist = hospital_a.add_staff("PHARMACIST")
    assert client.post("/care-assignments", headers=ward["admin"],
                       json={**body, "staff_id": pharmacist["user_id"]}).status_code == 400


def test_assignment_status_can_be_completed(client, ward):
    a = client.post("/care-assignments", headers=ward["doctor"], json={
        "patient_id": ward["patient_id"], "staff_id": ward["nurse"]["user_id"]}).json()
    r = client.patch(f"/care-assignments/{a['assignment_id']}/status", headers=ward["admin"], json={"status": "completed"})
    assert r.status_code == 200 and r.json()["status"] == "completed" and r.json()["end_date"]


def test_triage_has_no_lab_prescription_or_assignment_access(client, ward):
    pid, triage = ward["patient_id"], ward["triage"]
    assert client.post(f"/doctor/patients/{pid}/lab-requests", headers=triage, json={"test_type": "CBC"}).status_code == 403
    assert client.get(f"/doctor/patients/{pid}/lab-results", headers=triage).status_code == 403
    assert client.post(f"/doctor/patients/{pid}/prescriptions", headers=triage, json={"medication_name": "x", "dose": "1"}).status_code == 403
    assert client.get(f"/doctor/patients/{pid}/prescriptions", headers=triage).status_code == 403
    assert client.get(f"/doctor/patients/{pid}/assignments", headers=triage).status_code == 403
    assert client.get("/care-assignments", headers=triage).status_code == 403


# ── Lab catalog ─────────────────────────────────────────────────────────────
def test_catalog_has_100_tests_and_doctor_orders_from_it(client, ward):
    catalog = client.get("/lab-catalog", headers=ward["doctor"]).json()
    assert catalog["total"] == 100 and "Hematology" in catalog["categories"]
    cbc = next(t for t in catalog["tests"] if t["code"] == "CBC")
    r = client.post(f"/doctor/patients/{ward['patient_id']}/lab-requests", headers=ward["doctor"],
                    json={"test_type_id": cbc["id"], "priority": "urgent"})
    assert r.status_code == 201, r.text
    assert r.json()["test_type"] == cbc["name"] and r.json()["test_code"] == "CBC"
    assert client.post(f"/doctor/patients/{ward['patient_id']}/lab-requests", headers=ward["doctor"],
                       json={"test_type_id": 999999}).status_code == 400
    assert client.post(f"/doctor/patients/{ward['patient_id']}/lab-requests", headers=ward["doctor"],
                       json={}).status_code == 422


def test_hospital_specific_tests_stay_in_their_hospital(client, hospital_a, hospital_b, ward):
    r = client.post("/lab-catalog", headers=hospital_a.admin, json={"code": "xyz1", "name": "Local Test", "category": "Other"})
    assert r.status_code == 201, r.text
    assert client.post("/lab-catalog", headers=hospital_a.admin,
                       json={"code": "CBC", "name": "Dup", "category": "Other"}).status_code == 409
    codes_b = {t["code"] for t in client.get("/lab-catalog", headers=hospital_b.staff_headers("DOCTOR")).json()["tests"]}
    assert "XYZ1" not in codes_b and "CBC" in codes_b
    # Another hospital cannot order it.
    pid_b = hospital_b.register_patient(hospital_b.staff_headers("TRIAGE"))
    assert client.post(f"/doctor/patients/{pid_b}/lab-requests", headers=hospital_b.staff_headers("DOCTOR"),
                       json={"test_type_id": r.json()["id"]}).status_code == 400
    # The shared catalog cannot be edited by a hospital.
    cbc_id = next(t["id"] for t in client.get("/lab-catalog", headers=hospital_a.admin).json()["tests"] if t["code"] == "CBC")
    assert client.patch(f"/lab-catalog/{cbc_id}", headers=hospital_a.admin, json={"is_active": False}).status_code == 404


# ── Pharmacy queue ──────────────────────────────────────────────────────────
def test_pharmacist_sees_doctor_prescriptions_in_queue(client, hospital_a, ward):
    pharm = hospital_a.staff_headers("PHARMACIST")
    rx = client.post(f"/doctor/patients/{ward['patient_id']}/prescriptions", headers=ward["doctor"],
                     json={"medication_name": "Paracetamol", "dose": "500mg", "total_quantity": "10"})
    assert rx.status_code == 201
    queue = client.get("/pharmacy/prescriptions", headers=pharm).json()
    assert queue["total"] == 1
    item = queue["prescriptions"][0]
    assert item["patient_name"] == "Aminata Kamara" and item["doctor_name"] == "Dr Sesay" and item["in_stock"] is None
    assert client.get("/pharmacy/summary", headers=pharm).json()["pending"] == 1
    assert client.get("/pharmacy/prescriptions", headers=ward["doctor"]).status_code == 403

    client.post("/pharmacy/drugs", headers=pharm, json={"name": "Paracetamol", "quantity_in_stock": 50})
    assert client.get("/pharmacy/formulary", headers=ward["doctor"]).json()["drugs"][0]["in_stock"] is True
    assert client.post(f"/pharmacy/prescriptions/{item['prescription_id']}/dispense", headers=pharm).status_code == 200
    assert client.get("/pharmacy/prescriptions", headers=pharm).json()["total"] == 0
    assert client.get("/pharmacy/prescriptions", headers=pharm, params={"status": "dispensed"}).json()["total"] == 1


# ── Feedback ────────────────────────────────────────────────────────────────
def test_staff_send_feedback_and_admin_responds(client, ward):
    nurse = ward["nurse_headers"]
    r = client.post("/feedback", headers=nurse, json={
        "category": "complaint", "subject": "Night shift staffing", "message": "Only one nurse on ward B.", "is_anonymous": True})
    assert r.status_code == 201, r.text
    client.post("/feedback", headers=ward["triage"], json={"category": "suggestion", "subject": "Queue screen", "message": "Add a screen."})

    listed = client.get("/feedback", headers=ward["admin"]).json()
    assert listed["total"] == 2 and listed["counts"]["open"] == 2
    anonymous = next(f for f in listed["feedback"] if f["category"] == "complaint")
    assert anonymous["submitted_by_name"] is None and anonymous["submitted_by_role"] is None

    r = client.patch(f"/feedback/{anonymous['feedback_id']}", headers=ward["admin"],
                     json={"admin_response": "A second nurse starts Monday.", "status": "resolved"})
    assert r.status_code == 200
    mine = client.get("/feedback/mine", headers=nurse).json()["feedback"]
    assert len(mine) == 1 and mine[0]["admin_response"] == "A second nurse starts Monday." and mine[0]["status"] == "resolved"

    assert client.get("/feedback", headers=nurse).status_code == 403
    assert client.post("/feedback", headers=ward["admin"], json={"category": "suggestion", "subject": "abc", "message": "hello"}).status_code == 403


# ── Reports and cards ───────────────────────────────────────────────────────
def test_doctor_generates_patient_report(client, ward):
    pid = ward["patient_id"]
    client.post(f"/doctor/patients/{pid}/consultations", headers=ward["doctor"], json={"diagnosis": "Malaria"})
    r = client.get(f"/doctor/patients/{pid}/report", headers=ward["doctor"])
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    assert client.get(f"/doctor/patients/{pid}/report", headers=ward["triage"]).status_code == 403
    assert client.get(f"/doctor/patients/{pid}/report", headers=ward["admin"]).status_code == 403


def test_triage_prints_patient_card_for_own_hospital_only(client, hospital_b, ward):
    r = client.get(f"/triage/patients/{ward['patient_id']}/id-card", headers=ward["triage"])
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert client.get(f"/triage/patients/{ward['patient_id']}/id-card",
                      headers=hospital_b.staff_headers("TRIAGE")).status_code == 404


@pytest.fixture
def known_secrets(monkeypatch):
    issued = []

    def fake_token(_n):
        issued.append(f"test-badge-secret-{len(issued):04d}-padding-padding")
        return issued[-1]

    monkeypatch.setattr(badge_service.secrets, "token_urlsafe", fake_token)
    return issued


def test_staff_id_card_qr_signs_in_and_reprint_or_revoke_disables_it(client, hospital_a, ward, known_secrets):
    nurse_id = ward["nurse"]["user_id"]
    body = {"user_ids": [nurse_id], "login_url": "https://welbody.example.org/"}
    r = client.post("/admin/badges/cards", headers=hospital_a.admin, json=body)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    first = known_secrets[-1]

    # First use on this browser also asks for the password (see test_profile_devices.py).
    login = client.post("/auth/badge-login", json={"token": f"https://welbody.example.org/badge-login#{first}",
                                                   "password": PASSWORD})
    assert login.status_code == 200, login.text
    assert login.json()["user_id"] == nurse_id and login.json()["role"] == "NURSE"
    client.cookies.delete("wb_refresh")  # sign out, but keep this browser's trusted-device cookie

    client.post("/admin/badges/cards", headers=hospital_a.admin, json=body)  # reprint
    assert client.post("/auth/badge-login", json={"token": first}).status_code == 401
    second = known_secrets[-1]
    assert client.post("/auth/badge-login", json={"token": second}).status_code == 200
    client.cookies.delete("wb_refresh")

    status = {s["user_id"]: s for s in client.get("/admin/badges", headers=hospital_a.admin).json()["staff"]}
    assert status[nurse_id]["badge"]["last_used_at"]

    assert client.post(f"/admin/badges/{nurse_id}/revoke", headers=hospital_a.admin).status_code == 204
    assert client.post("/auth/badge-login", json={"token": second}).status_code == 401


def test_badges_are_not_for_admins_or_inactive_staff(client, hospital_a, ward, known_secrets):
    admin_id = client.get("/auth/me", headers=hospital_a.admin).json()["user_id"]
    body = {"user_ids": [admin_id], "login_url": "https://welbody.example.org"}
    assert client.post("/admin/badges/cards", headers=hospital_a.admin, json=body).status_code == 400

    nurse_id = ward["nurse"]["user_id"]
    client.post("/admin/badges/cards", headers=hospital_a.admin, json={**body, "user_ids": [nurse_id]})
    client.put(f"/admin/users/{nurse_id}", headers=hospital_a.admin, json={"is_active": False})
    assert client.post("/auth/badge-login", json={"token": known_secrets[-1]}).status_code == 401
    assert client.post("/admin/badges/cards", headers=ward["doctor"], json=body).status_code == 403


def test_other_hospital_cannot_print_my_staff_cards(client, hospital_b, ward):
    r = client.post("/admin/badges/cards", headers=hospital_b.admin,
                    json={"user_ids": [ward["nurse"]["user_id"]], "login_url": "https://x.example.org"})
    assert r.status_code == 404


# ── Analytics and export ────────────────────────────────────────────────────
def test_admin_analytics(client, ward):
    client.post(f"/doctor/patients/{ward['patient_id']}/consultations", headers=ward["doctor"], json={"diagnosis": "Malaria"})
    data = client.get("/admin/analytics", headers=ward["admin"], params={"days": 7}).json()
    assert data["kpis"]["patients_total"] == 1 and data["kpis"]["consultations"] == 1
    assert len(data["daily"]["patients"]) == 7 and sum(d["count"] for d in data["daily"]["patients"]) == 1
    assert data["breakdown"]["top_diagnoses"] == [{"label": "Malaria", "count": 1}]
    assert client.get("/admin/analytics", headers=ward["doctor"]).status_code == 403


def test_admin_exports_excel_and_csv_without_secrets(client, hospital_b, ward):
    r = client.get("/admin/export", headers=ward["admin"], params={"format": "xlsx"})
    assert r.status_code == 200, r.text
    wb = load_workbook(io.BytesIO(r.content))
    assert {"Summary", "Patients", "Staff", "Prescriptions", "Audit log", "Data dictionary"} <= set(wb.sheetnames)
    patients = list(wb["Patients"].values)
    assert patients[0][0] == "Patient ID" and patients[1][0] == ward["patient_id"] and len(patients) == 2
    staff_headers = [h.lower() for h in next(wb["Staff"].values)]
    assert not any("password" in h or "hash" in h for h in staff_headers)

    one = client.get("/admin/export", headers=ward["admin"], params={"format": "csv", "datasets": "patients"})
    rows = list(csv.reader(io.StringIO(one.content.decode("utf-8-sig"))))
    assert rows[1][0] == ward["patient_id"]

    many = client.get("/admin/export", headers=ward["admin"], params={"format": "csv", "datasets": "patients,staff"})
    assert set(zipfile.ZipFile(io.BytesIO(many.content)).namelist()) == {"README.txt", "patients.csv", "staff.csv"}

    # Hospital B's export holds none of hospital A's patients.
    other = load_workbook(io.BytesIO(client.get("/admin/export", headers=hospital_b.admin).content))
    assert len(list(other["Patients"].values)) == 1

    assert client.get("/admin/export", headers=ward["doctor"]).status_code == 403
    assert client.get("/admin/export", headers=ward["admin"], params={"datasets": "users_passwords"}).status_code == 400
    logs = client.get("/admin/audit-logs", headers=ward["admin"], params={"event_type": "DATA_EXPORT"}).json()
    assert logs["total"] >= 3


def test_export_keeps_formulas_as_text(client, hospital_a, ward):
    client.post("/feedback", headers=ward["triage"], json={
        "category": "suggestion", "subject": "=HYPERLINK(\"http://evil\")", "message": "=1+1 test"})
    wb = load_workbook(io.BytesIO(client.get("/admin/export", headers=hospital_a.admin,
                                             params={"datasets": "feedback"}).content))
    cell = wb["Feedback"]["C2"]
    assert cell.data_type == "s"
    csv_text = client.get("/admin/export", headers=hospital_a.admin,
                          params={"format": "csv", "datasets": "feedback"}).content.decode("utf-8-sig")
    assert "'=HYPERLINK" in csv_text


# ── Several lab tests in one order ──────────────────────────────────────────
def test_doctor_orders_several_tests_at_once(client, ward):
    catalog = client.get("/lab-catalog", headers=ward["doctor"]).json()["tests"]
    ids = {t["code"]: t["id"] for t in catalog}
    url = f"/doctor/patients/{ward['patient_id']}/lab-requests/batch"
    r = client.post(url, headers=ward["doctor"], json={
        "test_type_ids": [ids["CBC"], ids["MPRDT"], ids["CBC"]], "other_tests": ["  Sickle cell screen "],
        "priority": "urgent", "clinical_indication": "Fever for 3 days",
    })
    assert r.status_code == 201, r.text
    created = r.json()
    assert [x["test_type"] for x in created] == [
        "Complete Blood Count (FBC)", "Malaria Rapid Diagnostic Test (RDT)", "Sickle cell screen"]
    assert len({x["request_id"] for x in created}) == 3
    assert all(x["priority"] == "urgent" for x in created)

    listed = client.get(f"/doctor/patients/{ward['patient_id']}/lab-requests", headers=ward["doctor"]).json()
    assert len(listed) == 3

    # All or nothing: one unknown test means none are created.
    bad = client.post(url, headers=ward["doctor"], json={"test_type_ids": [ids["ESR"], 999999]})
    assert bad.status_code == 400
    assert client.post(url, headers=ward["doctor"], json={"test_type_ids": []}).status_code == 422
    assert len(client.get(f"/doctor/patients/{ward['patient_id']}/lab-requests", headers=ward["doctor"]).json()) == 3
    assert client.post(url, headers=ward["triage"], json={"test_type_ids": [ids["CBC"]]}).status_code == 403
