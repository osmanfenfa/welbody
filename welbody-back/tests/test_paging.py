"""Long lists: every record can be reached, once each, in a useful order."""
from datetime import datetime, timedelta

import pytest

from app.db.session import SessionLocal
from app.db.tenant import system_access
from app.models.appointment import Appointment


@pytest.fixture
def ward(hospital_a):
    triage = hospital_a.staff_headers("TRIAGE")
    doctor = hospital_a.add_staff("DOCTOR", "Dr Sesay")
    nurse = hospital_a.add_staff("NURSE", "Nurse Bangura")
    return {
        "patients": [hospital_a.register_patient(triage) for _ in range(5)],
        "doctor": hospital_a.login(doctor["username"]), "doctor_id": doctor["user_id"],
        "nurse_id": nurse["user_id"], "nurse": hospital_a.login(nurse["username"]), "admin": hospital_a.admin,
    }


def _pages(client, url, headers, key, **params):
    rows, total = [], 1
    while len(rows) < total:
        body = client.get(url, headers=headers, params={**params, "skip": len(rows), "limit": 2}).json()
        assert body[key], "a page came back empty before the end"
        rows, total = rows + body[key], body["total"]
    return rows


def test_upcoming_appointments_come_before_past_ones(client, ward):
    now = datetime.utcnow()
    ids = {}
    for days in (3, 1, 2, 4, 5):
        r = client.post("/appointments", headers=ward["admin"], json={
            "patient_id": ward["patients"][0], "doctor_id": ward["doctor_id"],
            "scheduled_date": (now + timedelta(days=days)).isoformat() + "Z"})
        assert r.status_code == 201, r.text
        ids[days] = r.json()["appointment_id"]
    with SessionLocal() as db, system_access(db):  # two of them were in the past
        for days, ago in ((4, 1), (5, 9)):
            db.query(Appointment).filter(Appointment.appointment_id == ids[days]).update(
                {"scheduled_date": now - timedelta(days=ago)})
        db.commit()
    rows = _pages(client, "/appointments", ward["admin"], "appointments", order="upcoming")
    assert [r["appointment_id"] for r in rows] == [ids[1], ids[2], ids[3], ids[4], ids[5]]


def test_a_nurse_reaches_every_assignment_with_the_latest_diagnosis(client, ward):
    made = {}
    for n, pid in enumerate(ward["patients"]):
        for diagnosis in ("malaria", f"typhoid {n}"):
            assert client.post(f"/doctor/patients/{pid}/consultations", headers=ward["doctor"],
                               json={"diagnosis": diagnosis}).status_code == 201
        r = client.post("/care-assignments", headers=ward["admin"], json={
            "patient_id": pid, "staff_id": ward["nurse_id"], "task_description": f"round {n}"})
        assert r.status_code == 201, r.text
        made[r.json()["assignment_id"]] = f"typhoid {n}"
    rows = _pages(client, "/nursing/my-assignments", ward["nurse"], "assignments")
    assert len(rows) == 5
    assert {r["assignment_id"]: r["latest_diagnosis"] for r in rows} == made
    assert {r["patient_name"] for r in rows} == {"Aminata Kamara"}
