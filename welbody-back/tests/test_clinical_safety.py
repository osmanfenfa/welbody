"""Clinical safety: allergy and interaction warnings when prescribing, lab results flagged
against the normal range (critical ones by SMS too), and SMS appointment reminders."""
from datetime import datetime, timedelta, timezone

import pytest

from app.services import lab_ranges, notification_service, sms_service


@pytest.fixture
def ward(client, hospital_a):
    triage = hospital_a.staff_headers("TRIAGE")
    doctor = hospital_a.add_staff("DOCTOR", "Dr Sesay")
    tech = hospital_a.add_staff("LAB_TECHNICIAN", "Ibrahim Lab")
    r = client.put(f"/admin/users/{doctor['user_id']}", headers=hospital_a.admin, json={"phone": "076 123 456"})
    assert r.status_code == 200, r.text
    return {"pid": hospital_a.register_patient(triage), "triage": triage,
            "doctor": hospital_a.login(doctor["username"]), "doctor_id": doctor["user_id"],
            "tech": hospital_a.login(tech["username"])}


def _rx(client, ward, name, **extra):
    return client.post(f"/doctor/patients/{ward['pid']}/prescriptions", headers=ward["doctor"],
                       json={"medication_name": name, "dose": "1 tab", **extra})


def test_allergy_and_interaction_warnings_stop_prescribing_until_a_reason_is_given(client, ward):
    allergy = client.post(f"/records/patients/{ward['pid']}/sections/allergies/items", headers=ward["doctor"],
                          json={"allergen": "Penicillin", "severity": "Severe", "status": "Active"})
    assert allergy.status_code == 201, allergy.text

    check = client.post(f"/doctor/patients/{ward['pid']}/prescriptions/check", headers=ward["doctor"],
                        json={"medication_name": "Amoxicillin 500mg"}).json()["warnings"]
    assert check[0]["kind"] == "allergy" and check[0]["severity"] == "high"

    blocked = _rx(client, ward, "Amoxicillin 500mg")
    assert blocked.status_code == 409 and blocked.json()["detail"]["code"] == "prescription_safety"
    ok = _rx(client, ward, "Amoxicillin 500mg", override_reason="Childhood rash only; benefit outweighs risk")
    assert ok.status_code == 201 and "Prescribed despite warning" in ok.json()["precautions"]

    # Cross-reaction is a caution only: it goes through.
    assert _rx(client, ward, "Ceftriaxone 1g").status_code == 201

    # Quinine already given: artemether-lumefantrine is a serious interaction.
    assert _rx(client, ward, "Quinine 600mg").status_code == 201
    warn = client.post(f"/doctor/patients/{ward['pid']}/prescriptions/check", headers=ward["doctor"],
                       json={"medication_name": "Coartem 20/120"}).json()["warnings"]
    assert any(w["kind"] == "interaction" and w["with"] == "Quinine 600mg" for w in warn)
    assert _rx(client, ward, "Coartem 20/120").status_code == 409
    # Something unrelated has no warnings.
    assert client.post(f"/doctor/patients/{ward['pid']}/prescriptions/check", headers=ward["doctor"],
                       json={"medication_name": "Oral rehydration salts"}).json()["warnings"] == []


def _order(client, ward, code):
    catalog = {t["code"]: t["id"] for t in client.get("/lab-catalog", headers=ward["doctor"]).json()["tests"]}
    req = client.post(f"/doctor/patients/{ward['pid']}/lab-requests/batch", headers=ward["doctor"],
                      json={"test_type_ids": [catalog[code]]}).json()[0]
    client.put(f"/lab-technician/requests/{req['request_id']}/start", headers=ward["tech"])
    return req["request_id"]


def test_results_are_flagged_against_the_normal_range(client, ward):
    sms_service.outbox.clear()
    rid = _order(client, ward, "HB")
    r = client.post("/lab-technician/results", headers=ward["tech"], json={"request_id": rid, "result_numeric": 10.5})
    assert r.status_code == 201, r.text
    # Female patient: 12.0-15.5 g/dL.
    assert r.json()["abnormal_flag"] == "Abnormal" and r.json()["interpretation"] == "Low"
    assert r.json()["reference_range"] == "M 13.5-17.5; F 12.0-15.5" and r.json()["result_unit"] == "g/dL"
    assert not sms_service.outbox

    rid = _order(client, ward, "K")
    r = client.post("/lab-technician/results", headers=ward["tech"], json={"request_id": rid, "result_numeric": 6.9})
    assert r.json()["abnormal_flag"] == "Critical"
    titles = [n["title"] for n in client.get("/notifications", headers=ward["doctor"]).json()["notifications"]]
    assert any(t.startswith("Critical lab result") for t in titles)
    # The doctor also gets an SMS, without the patient's name or the value.
    assert sms_service.outbox[-1]["to"] == "+23276123456"
    assert "CRITICAL" in sms_service.outbox[-1]["text"] and "6.9" not in sms_service.outbox[-1]["text"]

    # A flag the technician chose is kept.
    rid = _order(client, ward, "WBC")
    r = client.post("/lab-technician/results", headers=ward["tech"],
                    json={"request_id": rid, "result_numeric": 12.0, "abnormal_flag": "Normal"})
    assert r.json()["abnormal_flag"] == "Normal"


def test_range_parsing():
    assert lab_ranges.parse_range("M 13.5-17.5; F 12.0-15.5", "Male") == (13.5, 17.5)
    assert lab_ranges.parse_range("M 13.5-17.5; F 12.0-15.5", None) == (12.0, 17.5)
    assert lab_ranges.parse_range("< 200") == (None, 200.0)
    assert lab_ranges.parse_range("> 40") == (40.0, None)
    assert lab_ranges.assess("MPRDT", "Negative", "F", None, "Positive (P. falciparum)") == ("Abnormal", "Positive")
    assert lab_ranges.assess("HIV", "Non-reactive", "F", None, "Non-reactive") == ("Normal", None)
    assert lab_ranges.assess("LASSA", "Not detected", "M", None, "Detected")[0] == "Critical"
    assert lab_ranges.assess("UCS", "No significant growth", None, None, "No significant growth") == ("Normal", None)
    assert sms_service.normalise("076 123 456") == "+23276123456"
    assert sms_service.normalise("+232 88 000 111") == "+23288000111"
    assert sms_service.normalise("12") is None


def test_patients_get_one_sms_reminder_before_an_appointment(client, ward, hospital_a):
    sms_service.outbox.clear()
    r = client.post("/triage/patients/register", headers=ward["triage"], json={
        "first_name": "Isatu", "last_name": "Bah", "gender": "F", "complaints": "review", "phone": "077 555 010"})
    pid = r.json()["patient_id"]
    when = (datetime.now(timezone.utc) + timedelta(hours=20)).replace(second=0, microsecond=0)
    appt = client.post("/appointments", headers=ward["triage"], json={
        "patient_id": pid, "doctor_id": ward["doctor_id"], "scheduled_date": when.isoformat().replace("+00:00", "Z")})
    assert appt.status_code == 201, appt.text
    for _ in range(2):
        notification_service.reset()
        client.get("/notifications", headers=ward["doctor"])
    reminders = [m for m in sms_service.outbox if m["to"] == "+23277555010"]
    assert len(reminders) == 1 and "appointment at" in reminders[0]["text"] and "review" not in reminders[0]["text"]


# ── Bulk staff import (setting up a new hospital) ─────────────────────────────
def test_admin_imports_staff_from_a_spreadsheet(client, hospital_a, hospital_b):
    admin = hospital_a.admin
    taken = hospital_b.add_staff("NURSE", "Other Hospital Nurse")["username"]
    csv_text = ("Full name,Role,Username,Phone,Email,Department,Licence number,Licence expiry\n"
                "Fatmata Koroma,Midwife,,076 123 456,,,SLNMC-12345,2027-12-31\n"
                "Dr Mohamed Kamara,Medical officer,mkamara,,m.kamara@example.org,,,\n"
                f"Someone,Nurse,{taken},,,,,\n"
                "No Role Person,Cleaner,,,,,,\n")
    headers = {**admin, "Content-Type": "text/csv"}
    check = client.post("/admin/staff-import", headers=headers, content=csv_text.encode())
    assert check.status_code == 200, check.text
    rows = check.json()["rows"]
    assert check.json()["summary"] == {"rows": 4, "create": 2, "errors": 2}
    assert rows[0]["username"] == "fkoroma" and rows[0]["role"] == "NURSE"
    assert "already used" in rows[2]["errors"][0] and "not known" in rows[3]["errors"][0]
    assert client.get("/admin/users", headers=admin).json()["total"] == 1  # a dry run creates nothing

    done = client.post("/admin/staff-import", headers=headers, params={"dry_run": "false"}, content=csv_text.encode())
    assert done.status_code == 200 and done.headers["cache-control"] == "no-store"
    created = done.json()["created"]
    assert [c["username"] for c in created] == ["fkoroma", "mkamara"]
    # The temporary password works once handed over; the licence is on file.
    nurse = hospital_a.login("fkoroma", created[0]["temporary_password"])
    creds = client.get("/credentials/mine", headers=nurse).json()["credentials"]
    assert creds[0]["number"] == "SLNMC-12345" and creds[0]["expires_on"] == "2027-12-31"
    assert client.post("/admin/staff-import", headers={**nurse, "Content-Type": "text/csv"},
                       content=csv_text.encode()).status_code == 403
    tpl = client.get("/admin/staff-import/template", headers=admin, params={"format": "csv"})
    assert tpl.status_code == 200 and "Full name,Role" in tpl.text
