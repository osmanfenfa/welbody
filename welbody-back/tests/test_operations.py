"""Hospital operations: rota, swaps, leave, announcements, credentials, workload, wards and
beds, handover, tasks and notifications, free care, stock forecast, equipment."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app.models.triage import Triage


def _today():
    return date.today().isoformat()


def _days(n):
    return (date.today() + timedelta(days=n)).isoformat()


def _now_hhmm(minutes=0):
    t = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    return f"{t:%H:%M}"


def _titles(client, headers):
    r = client.get("/notifications", headers=headers)
    assert r.status_code == 200, r.text
    return [n["title"] for n in r.json()["notifications"]]


@pytest.fixture
def team(client, hospital_a):
    h = hospital_a
    people = {
        "nurse_a": h.add_staff("NURSE", "Nurse Bangura"), "nurse_b": h.add_staff("NURSE", "Nurse Koroma"),
        "doctor": h.add_staff("DOCTOR", "Dr Sesay"), "doctor_b": h.add_staff("DOCTOR", "Dr Kanu"),
        "triage": h.add_staff("TRIAGE", "Fatmata Triage"), "triage_b": h.add_staff("TRIAGE", "Isata Triage"),
        "pharmacist": h.add_staff("PHARMACIST", "Mariama Pharmacy"), "lab": h.add_staff("LAB_TECHNICIAN", "Ibrahim Lab"),
    }
    out = {k: {**v, "h": h.login(v["username"])} for k, v in people.items()}
    out["admin"] = {"h": h.admin}
    return out


def _register(client, headers, **extra):
    body = {"first_name": "Aminata", "last_name": "Kamara", "sex": "Female", "age": 34, "complaints": "Fever"}
    body.update(extra)
    r = client.post("/triage/patients/register", headers=headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()["patient_id"]


# ── Rota and attendance ─────────────────────────────────────────────────────
def test_rota_shifts_and_clock_in_window(client, team):
    admin, nurse = team["admin"]["h"], team["nurse_a"]
    r = client.post("/rota/shifts", headers=admin, json={
        "user_id": nurse["user_id"], "dates": [_today()], "shift_type": "Custom",
        "start_time": _now_hhmm(-30) if _now_hhmm(-30) < _now_hhmm() else "00:00", "end_time": "23:59", "ward": "Ward A"})
    assert r.status_code == 201, r.text
    today_shift = r.json()["shifts"][0]["shift_id"]
    r = client.post("/rota/shifts", headers=admin, json={"user_id": nurse["user_id"], "dates": [_days(2), _days(3)],
                                                          "shift_type": "Night"})
    assert r.status_code == 201 and r.json()["shifts"][0]["start_time"] == "20:00"
    later = r.json()["shifts"][0]["shift_id"]
    # The same shift twice on one day is refused.
    again = client.post("/rota/shifts", headers=admin, json={"user_id": nurse["user_id"], "dates": [_days(2)], "shift_type": "Night"})
    assert again.status_code == 409 and "already has a night shift" in again.json()["detail"]
    # Staff cannot build the rota.
    assert client.post("/rota/shifts", headers=nurse["h"], json={"user_id": nurse["user_id"], "dates": [_today()],
                                                                 "shift_type": "Day"}).status_code == 403

    mine = client.get("/rota/mine", headers=nurse["h"]).json()
    assert [s["shift_id"] for s in mine["shifts"]][:1] == [today_shift]
    assert "New shifts on the rota" in _titles(client, nurse["h"])

    # Clock in: only to your own shift, and not days early.
    assert client.post(f"/rota/shifts/{today_shift}/clock-in", headers=team["nurse_b"]["h"]).status_code == 403
    early = client.post(f"/rota/shifts/{later}/clock-in", headers=nurse["h"])
    assert early.status_code == 409 and "Too early" in early.json()["detail"]
    ok = client.post(f"/rota/shifts/{today_shift}/clock-in", headers=nurse["h"])
    assert ok.status_code == 200 and ok.json()["clock_in_at"] and ok.json()["can_clock_out"]
    assert client.post(f"/rota/shifts/{today_shift}/clock-in", headers=nurse["h"]).status_code == 409
    assert client.post(f"/rota/shifts/{today_shift}/clock-out", headers=nurse["h"]).json()["clock_out_at"]

    att = client.get("/rota/attendance", headers=admin, params={"date": _today()}).json()
    assert att["summary"]["clocked_in"] == 1
    week = client.get("/rota", headers=team["doctor"]["h"], params={"start": _today(), "days": 7}).json()
    assert len(week["shifts"]) == 3
    # A worked shift is kept: it can be cancelled, not deleted.
    assert client.delete(f"/rota/shifts/{today_shift}", headers=admin).status_code == 409


def test_shift_swap_needs_the_colleague_then_the_admin(client, team):
    admin, a, b = team["admin"]["h"], team["nurse_a"], team["nurse_b"]
    shift = client.post("/rota/shifts", headers=admin, json={"user_id": a["user_id"], "dates": [_days(1)],
                                                             "shift_type": "Morning"}).json()["shifts"][0]["shift_id"]
    assert client.post(f"/rota/shifts/{shift}/swap", headers=b["h"], json={"colleague_id": a["user_id"]}).status_code == 403
    swap = client.post(f"/rota/shifts/{shift}/swap", headers=a["h"], json={"colleague_id": b["user_id"], "reason": "Funeral"})
    assert swap.status_code == 201 and swap.json()["status"] == "Waiting for colleague"
    sid = swap.json()["swap_id"]
    assert "Nurse Bangura asks you to take a shift" in _titles(client, b["h"])
    # The admin cannot approve before the colleague agrees.
    assert client.post(f"/rota/swaps/{sid}/decide", headers=admin, json={"approve": True}).status_code == 409
    assert client.post(f"/rota/swaps/{sid}/respond", headers=a["h"], json={"accept": True}).status_code == 403
    assert client.post(f"/rota/swaps/{sid}/respond", headers=b["h"], json={"accept": True}).json()["status"] == "Waiting for approval"
    assert "A shift swap needs your approval" in _titles(client, admin)
    done = client.post(f"/rota/swaps/{sid}/decide", headers=admin, json={"approve": True})
    assert done.status_code == 200 and done.json()["shift"]["user_id"] == b["user_id"]
    assert done.json()["shift"]["staff_name"] == "Nurse Koroma"
    assert "Shift swap approved" in _titles(client, a["h"])


def test_approved_leave_takes_shifts_off_the_rota(client, team):
    admin, nurse = team["admin"]["h"], team["nurse_a"]
    client.post("/rota/shifts", headers=admin, json={"user_id": nurse["user_id"], "dates": [_days(5), _days(6)],
                                                     "shift_type": "Day"})
    bad = client.post("/leave", headers=nurse["h"], json={"leave_type": "Annual", "start_date": _days(7), "end_date": _days(5)})
    assert bad.status_code == 422 and "before the first day" in bad.json()["detail"]
    r = client.post("/leave", headers=nurse["h"], json={"leave_type": "Annual", "start_date": _days(5), "end_date": _days(8)})
    assert r.status_code == 201 and r.json()["shifts_affected"] == 2 and r.json()["days"] == 4
    lid = r.json()["leave_id"]
    assert client.post("/leave", headers=nurse["h"], json={"leave_type": "Sick", "start_date": _days(6),
                                                           "end_date": _days(6)}).status_code == 409
    assert "Leave request from Nurse Bangura" in _titles(client, admin)
    assert client.get("/leave", headers=nurse["h"]).status_code == 403
    assert client.get("/leave", headers=admin).json()["pending"] == 1

    ok = client.post(f"/leave/{lid}/decide", headers=admin, json={"approve": True})
    assert ok.status_code == 200 and ok.json()["shifts_affected"] == 2
    statuses = {s["status"] for s in client.get("/rota/mine", headers=nurse["h"]).json()["shifts"]}
    assert statuses == {"On Leave"}
    blocked = client.post("/rota/shifts", headers=admin, json={"user_id": nurse["user_id"], "dates": [_days(7)],
                                                               "shift_type": "Night"})
    assert blocked.status_code == 409 and "on annual leave" in blocked.json()["detail"]
    assert "Leave approved" in _titles(client, nurse["h"])
    # Cancelling approved leave before it starts puts the shifts back.
    back = client.post(f"/leave/{lid}/cancel", headers=nurse["h"])
    assert back.status_code == 200 and back.json()["shifts_affected"] == 2
    assert {s["status"] for s in client.get("/rota/mine", headers=nurse["h"]).json()["shifts"]} == {"Scheduled"}


# ── Announcements ───────────────────────────────────────────────────────────
def test_announcements_reach_their_audience_with_read_receipts(client, team):
    admin = team["admin"]["h"]
    r = client.post("/announcements", headers=admin, json={"title": "New malaria protocol", "body": "Read the attached.",
                                                           "audience": ["NURSE"], "priority": "Important"})
    assert r.status_code == 201, r.text
    aid = r.json()["announcement_id"]
    nurse_view = client.get("/announcements", headers=team["nurse_a"]["h"]).json()
    assert nurse_view["unread"] == 1 and nurse_view["announcements"][0]["title"] == "New malaria protocol"
    assert client.get("/announcements", headers=team["doctor"]["h"]).json()["announcements"] == []
    assert "New malaria protocol" in _titles(client, team["nurse_b"]["h"])
    client.post(f"/announcements/{aid}/read", headers=team["nurse_a"]["h"])
    admin_view = client.get("/announcements", headers=admin).json()["announcements"][0]
    assert (admin_view["read_count"], admin_view["audience_count"]) == (1, 2)
    receipts = client.get(f"/announcements/{aid}/receipts", headers=admin).json()
    assert [p["name"] for p in receipts["read"]] == ["Nurse Bangura"]
    assert [p["name"] for p in receipts["not_read"]] == ["Nurse Koroma"]
    assert client.post("/announcements", headers=team["doctor"]["h"], json={"title": "x" * 5, "body": "yyyy"}).status_code == 403


# ── Licences and training ───────────────────────────────────────────────────
def test_credentials_expiring_raise_one_alert(client, team):
    admin, nurse = team["admin"]["h"], team["nurse_a"]
    r = client.post("/credentials", headers=admin, json={"user_id": nurse["user_id"], "kind": "Registration",
                                                         "name": "Nursing council registration", "expires_on": _days(10)})
    assert r.status_code == 201 and r.json()["state"] == "Expires soon" and r.json()["days_left"] == 10
    client.post("/credentials", headers=admin, json={"user_id": nurse["user_id"], "kind": "Training",
                                                     "name": "Basic life support", "expires_on": _days(-3)})
    mine = client.get("/credentials/mine", headers=nurse["h"]).json()["credentials"]
    assert [c["state"] for c in mine] == ["Expired", "Expires soon"]
    titles = _titles(client, nurse["h"])
    assert "Expires soon: Nursing council registration" in titles and "Expired: Basic life support" in titles
    _titles(client, nurse["h"])
    assert _titles(client, nurse["h"]).count("Expires soon: Nursing council registration") == 1
    assert "Expired: Basic life support" in _titles(client, admin)
    assert client.get("/credentials", headers=nurse["h"]).status_code == 403
    bad = client.post("/credentials", headers=admin, json={"user_id": nurse["user_id"], "kind": "Licence", "name": "Licence",
                                                           "issued_on": _days(0), "expires_on": _days(-1)})
    assert bad.status_code == 422



def test_staff_download_their_licences_as_pdf(client, team):
    admin, nurse, other = team["admin"]["h"], team["nurse_a"], team["nurse_b"]
    crd = client.post("/credentials", headers=admin, json={"user_id": nurse["user_id"], "kind": "Licence",
                                                           "name": "Nursing licence", "number": "SLNMC-123",
                                                           "issuer": "SL Nurses and Midwives Council",
                                                           "expires_on": _days(200)}).json()["credential_id"]
    for url, headers in (("/credentials/mine/pdf", nurse["h"]), (f"/credentials/{crd}/pdf", nurse["h"]),
                         (f"/credentials/staff/{nurse['user_id']}/pdf", admin), (f"/credentials/{crd}/pdf", admin)):
        r = client.get(url, headers=headers)
        assert r.status_code == 200, (url, r.text)
        assert r.content.startswith(b"%PDF") and "attachment" in r.headers["content-disposition"]
    # Someone else's item stays private; the full record of another person is for the admin only.
    assert client.get(f"/credentials/{crd}/pdf", headers=other["h"]).status_code == 404
    assert client.get(f"/credentials/staff/{nurse['user_id']}/pdf", headers=other["h"]).status_code == 403
    assert client.get("/credentials/mine/pdf", headers=other["h"]).status_code == 200


# ── Workload ────────────────────────────────────────────────────────────────
def test_workload_counts_patients_per_person(client, team):
    pid = _register(client, team["triage"]["h"])
    pid2 = _register(client, team["triage"]["h"], first_name="Mohamed")
    for p in (pid, pid2):
        assert client.post("/care-assignments", headers=team["admin"]["h"],
                           json={"patient_id": p, "staff_id": team["nurse_a"]["user_id"]}).status_code == 201
    rows = {r["name"]: r for r in client.get("/workload", headers=team["admin"]["h"]).json()["staff"]}
    assert rows["Nurse Bangura"]["patients"] == 2 and rows["Nurse Koroma"]["patients"] == 0
    assert client.get("/workload", headers=team["nurse_a"]["h"]).status_code == 403
    assert client.get("/workload", headers=team["doctor"]["h"]).status_code == 200


# ── Wards and beds ──────────────────────────────────────────────────────────
def test_ward_board_admit_ready_and_discharge(client, team):
    admin = team["admin"]["h"]
    ward = client.post("/wards", headers=admin, json={"name": "Medical Ward", "kind": "Medical", "beds": 3})
    assert ward.status_code == 201
    pid = _register(client, team["triage"]["h"], category="Urgent")
    waiting_pid = _register(client, team["triage"]["h"], first_name="Hawa", category="Very Urgent")
    # The doctor decides admission in the record; the patient waits for a bed.
    visit = client.get(f"/records/patients/{waiting_pid}", headers=team["doctor"]["h"]).json()["encounters"][0]["encounter_id"]
    assert client.put(f"/records/patients/{waiting_pid}/sections/disposition", headers=team["doctor"]["h"],
                      params={"encounter_id": visit}, json={"disposition": "Admission"}).status_code == 200

    board = client.get("/wards/board", headers=team["nurse_a"]["h"]).json()
    assert board["counts"]["Free"] == 3 and len(board["waiting_for_admission"]) == 1
    # The nurse is not caring for this patient: initials only.
    assert board["waiting_for_admission"][0]["patient"]["name"] == "H.K."
    beds = board["wards"][0]["beds"]
    assert [b["label"] for b in beds] == ["1", "2", "3"]

    r = client.post(f"/wards/beds/{beds[0]['bed_id']}/admit", headers=team["triage"]["h"], json={"patient_id": pid})
    assert r.status_code == 200 and r.json()["status"] == "Occupied", r.text
    assert client.post(f"/wards/beds/{beds[1]['bed_id']}/admit", headers=team["triage"]["h"],
                       json={"patient_id": pid}).status_code == 409
    rec = client.get(f"/records/patients/{pid}", headers=team["doctor"]["h"]).json()
    assert rec["encounters"][0]["status"] == "Admitted"

    # Ready to go home is the doctor's call, not the nurse's.
    assert client.post(f"/wards/beds/{beds[0]['bed_id']}/ready", headers=team["nurse_a"]["h"], json={"ready": True}).status_code == 403
    ready = client.post(f"/wards/beds/{beds[0]['bed_id']}/ready", headers=team["doctor"]["h"], json={"ready": True})
    assert ready.status_code == 200 and ready.json()["ready_marked_by"] == "Dr Sesay"
    assert client.get("/wards/board", headers=admin).json()["ready_to_go_home"] == 1

    moved = client.post(f"/wards/beds/{beds[0]['bed_id']}/move", headers=team["triage"]["h"], json={"to_bed_id": beds[2]["bed_id"]})
    assert moved.status_code == 200
    out = client.post(f"/wards/beds/{beds[2]['bed_id']}/discharge", headers=team["triage"]["h"], json={"outcome": "Discharged"})
    assert out.status_code == 200 and out.json()["status"] == "Cleaning"
    rec = client.get(f"/records/patients/{pid}", headers=team["doctor"]["h"]).json()
    assert rec["encounters"][0]["status"] == "Discharged"
    assert client.put(f"/wards/beds/{beds[2]['bed_id']}/status", headers=team["nurse_a"]["h"],
                      json={"status": "Free"}).json()["status"] == "Free"
    assert client.post("/wards", headers=team["doctor"]["h"], json={"name": "X ward"}).status_code == 403
    assert client.get("/wards/board", headers=team["pharmacist"]["h"]).status_code == 403


# ── Handover ────────────────────────────────────────────────────────────────
def test_handover_follows_the_care_team(client, team):
    pid = _register(client, team["triage"]["h"])
    note = {"patient_id": pid, "situation": "Day 2 malaria, febrile overnight", "background": "On artesunate",
            "assessment": "Improving", "recommendation": "Repeat RDT at 18:00"}
    # A nurse writes handover only for her own patients.
    assert client.post("/handover", headers=team["nurse_a"]["h"], json=note).status_code == 403
    client.post("/care-assignments", headers=team["admin"]["h"], json={"patient_id": pid, "staff_id": team["nurse_a"]["user_id"]})
    r = client.post("/handover", headers=team["nurse_a"]["h"], json=note)
    assert r.status_code == 201 and r.json()["author_name"] == "Nurse Bangura"
    nid = r.json()["note_id"]
    assert client.get("/handover", headers=team["nurse_b"]["h"]).json()["notes"] == []
    seen = client.get("/handover", headers=team["doctor"]["h"]).json()["notes"]
    assert seen[0]["recommendation"] == "Repeat RDT at 18:00" and seen[0]["patient_name"] == "Aminata Kamara"
    assert client.post(f"/handover/{nid}/acknowledge", headers=team["nurse_a"]["h"]).status_code == 409
    ack = client.post(f"/handover/{nid}/acknowledge", headers=team["doctor"]["h"])
    assert ack.status_code == 200 and ack.json()["acknowledged_by_name"] == "Dr Sesay"
    assert client.get("/handover", headers=team["pharmacist"]["h"]).status_code == 403


# ── Tasks and alerts ────────────────────────────────────────────────────────
def test_tasks_fall_due_and_notify(client, team):
    pid = _register(client, team["triage"]["h"])
    t = client.post("/tasks", headers=team["triage"]["h"], json={"title": "Reassess bed 4", "kind": "reassess",
                                                                  "patient_id": pid, "due_in_minutes": 30})
    assert t.status_code == 201 and 29 <= t.json()["minutes_left"] <= 30
    assert "Due now: Reassess bed 4" not in _titles(client, team["triage"]["h"])
    due = client.post("/tasks", headers=team["triage"]["h"], json={"title": "Check BP", "patient_id": pid, "due_in_minutes": 0})
    assert "Due now: Check BP" in _titles(client, team["triage"]["h"])
    # Given to a colleague: they are told at once.
    client.post("/tasks", headers=team["doctor"]["h"], json={"title": "Fetch blood", "assignee_id": team["nurse_a"]["user_id"],
                                                             "due_in_minutes": 60})
    assert "New task: Fetch blood" in _titles(client, team["nurse_a"]["h"])
    # Patient details only for those who may see the patient.
    nurse_tasks = client.get("/tasks", headers=team["nurse_a"]["h"]).json()["open"]
    assert nurse_tasks[0]["title"] == "Fetch blood" and nurse_tasks[0]["patient_name"] is None
    assert client.post("/tasks", headers=team["nurse_a"]["h"], json={"title": "Look", "patient_id": pid}).status_code == 403
    assert client.post(f"/tasks/{due.json()['task_id']}/done", headers=team["nurse_a"]["h"]).status_code == 403
    assert client.post(f"/tasks/{due.json()['task_id']}/done", headers=team["triage"]["h"]).json()["status"] == "Done"
    unread = client.get("/notifications", headers=team["triage"]["h"]).json()["unread"]
    assert unread >= 1
    client.post("/notifications/read-all", headers=team["triage"]["h"])
    assert client.get("/notifications", headers=team["triage"]["h"]).json()["unread"] == 0


def test_patient_waiting_over_two_hours_alerts_the_triage_lead(client, team):
    from app.db.session import SessionLocal
    pid = _register(client, team["triage"]["h"])
    db = SessionLocal()
    db.info["rls_bypass"] = True  # see every hospital's rows (PostgreSQL row-level security)
    try:
        db.query(Triage).filter(Triage.patient_id == pid).update(
            {Triage.created_at: datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=3)})
        db.commit()
    finally:
        db.close()
    assert client.put(f"/workload/staff/{team['triage_b']['user_id']}/triage-lead", headers=team["admin"]["h"],
                      json={"is_triage_lead": True}).status_code == 200
    assert client.put(f"/workload/staff/{team['nurse_a']['user_id']}/triage-lead", headers=team["admin"]["h"],
                      json={"is_triage_lead": True}).status_code == 422
    assert "Patient waiting over 2 hours" in _titles(client, team["triage_b"]["h"])
    assert "Patient waiting over 2 hours" not in _titles(client, team["triage"]["h"])
    assert _titles(client, team["triage_b"]["h"]).count("Patient waiting over 2 hours") == 1


def test_lab_result_ready_goes_to_the_requesting_doctor(client, team):
    pid = _register(client, team["triage"]["h"])
    doc = team["doctor"]["h"]
    catalog = {t["code"]: t["id"] for t in client.get("/lab-catalog", headers=doc).json()["tests"]}
    req = client.post(f"/doctor/patients/{pid}/lab-requests/batch", headers=doc,
                      json={"test_type_ids": [catalog["MPRDT"]]}).json()[0]
    tech = team["lab"]["h"]
    client.put(f"/lab-technician/requests/{req['request_id']}/start", headers=tech)
    r = client.post("/lab-technician/results", headers=tech, json={"request_id": req["request_id"], "result_data": "Positive",
                                                                     "abnormal_flag": "Abnormal"})
    assert r.status_code == 201, r.text
    mine = client.get("/notifications", headers=doc).json()["notifications"]
    assert mine[0]["title"].startswith("Abnormal lab result:") and mine[0]["link"] == f"/patients/{pid}?tab=lab"
    assert "Positive" not in (mine[0]["body"] or "")
    assert not any("lab result" in t.lower() for t in _titles(client, team["doctor_b"]["h"]))
    # The doctor's Results tab.
    res = client.get("/doctor/lab-results", headers=doc).json()
    assert res["abnormal"] == 1 and res["waiting"] == 0
    assert res["results"][0]["result"] == "Positive" and res["results"][0]["patient_name"] == "Aminata Kamara"
    assert client.get("/doctor/lab-results", headers=team["doctor_b"]["h"]).json()["results"] == []
    assert client.get("/doctor/lab-results", headers=team["nurse_a"]["h"]).status_code == 403


# ── Free care ───────────────────────────────────────────────────────────────
def test_free_care_eligibility_and_monthly_claims(client, team):
    triage, admin, pharm, doc = team["triage"]["h"], team["admin"]["h"], team["pharmacist"]["h"], team["doctor"]["h"]
    child = _register(client, triage, first_name="Fatu", age=3)
    older = _register(client, triage, first_name="Sorie", age=7, sex="Male")
    info = client.get(f"/free-care/patients/{child}", headers=triage).json()
    assert info["suggestions"][0]["programme"] == "Children under five" and not info["covered"]
    bad = client.post(f"/free-care/patients/{older}/enrol", headers=triage,
                      json={"programme": "Children under five", "evidence": "Birth certificate"})
    assert bad.status_code == 422 and "7 years" in bad.json()["detail"]
    assert client.post(f"/free-care/patients/{child}/enrol", headers=triage,
                       json={"programme": "Children under five", "evidence": "Passport"}).status_code == 422
    ok = client.post(f"/free-care/patients/{child}/enrol", headers=triage,
                     json={"programme": "Children under five", "evidence": "Birth certificate", "evidence_reference": "BC-77"})
    assert ok.status_code == 201 and ok.json()["active"]
    assert client.post(f"/free-care/patients/{child}/enrol", headers=triage,
                       json={"programme": "Children under five", "evidence": "Birth certificate"}).status_code == 409
    assert client.get(f"/free-care/patients/{child}", headers=pharm).json()["covered"] is True

    drug = client.post("/pharmacy/drugs", headers=pharm, json={"name": "Amoxicillin", "quantity_in_stock": 100}).json()
    client.put(f"/pharmacy/drugs/{drug['drug_id']}", headers=pharm, json={"unit_cost": 1.5})
    for pid in (child, older):
        rx = client.post(f"/doctor/patients/{pid}/prescriptions", headers=doc,
                         json={"medication_name": "Amoxicillin", "dose": "250mg", "total_quantity": "10"}).json()
        assert client.post(f"/pharmacy/prescriptions/{rx['prescription_id']}/dispense", headers=pharm).status_code == 200
    month = date.today().strftime("%Y-%m")
    claims = client.get("/free-care/claims", headers=admin, params={"month": month}).json()
    assert len(claims["lines"]) == 1 and claims["lines"][0]["patient_id"] == child
    assert claims["programmes"][0]["patients"] == 1 and claims["programmes"][0]["quantity"] == 10
    csv_text = client.get("/free-care/claims.csv", headers=admin, params={"month": month}).text
    assert csv_text.splitlines()[0].startswith("date,programme,patient_id") and "Amoxicillin" in csv_text
    assert client.get("/free-care/claims", headers=triage, params={"month": month}).status_code == 403
    assert client.get("/free-care/claims", headers=admin, params={"month": "2026-13"}).status_code == 422


# ── Stock forecast ──────────────────────────────────────────────────────────
def test_stock_forecast_from_dispensing_and_expiry(client, team):
    pharm, doc = team["pharmacist"]["h"], team["doctor"]["h"]
    pid = _register(client, team["triage"]["h"])
    client.post("/pharmacy/drugs", headers=pharm, json={"name": "Amoxicillin", "quantity_in_stock": 100})
    client.post("/pharmacy/drugs", headers=pharm, json={"name": "ORS", "quantity_in_stock": 40,
                                                        "expiration_date": (date.today() - timedelta(days=2)).isoformat()})
    soon = (date.today() + timedelta(days=40)).strftime("%m/%Y")
    client.post("/pharmacy/drugs", headers=pharm, json={"name": "Zinc", "quantity_in_stock": 0, "expiration_date": soon})
    for _ in range(3):
        rx = client.post(f"/doctor/patients/{pid}/prescriptions", headers=doc,
                         json={"medication_name": "Amoxicillin", "dose": "500mg", "total_quantity": "30"}).json()
        client.post(f"/pharmacy/prescriptions/{rx['prescription_id']}/dispense", headers=pharm)
    f = client.get("/stock/forecast", headers=pharm, params={"window_days": 30}).json()
    rows = {r["name"]: r for r in f["drugs"]}
    amox = rows["Amoxicillin"]
    assert amox["stock"] == 10 and amox["used_in_window"] == 90 and amox["per_day"] == 3.0
    assert amox["days_left"] == 3 and amox["state"] == "Runs out within 7 days" and amox["suggested_order"] == 80
    assert rows["ORS"]["expiry_state"] == "Expired"
    assert rows["Zinc"]["state"] == "Out of stock" and rows["Zinc"]["expiry_state"] == "Expires within 90 days"
    assert f["drugs"][0]["name"] == "Zinc"
    assert client.get("/stock/forecast", headers=team["nurse_a"]["h"]).status_code == 403


# ── Equipment ───────────────────────────────────────────────────────────────
def test_equipment_fault_from_the_ward_and_service(client, team):
    admin, nurse = team["admin"]["h"], team["nurse_a"]["h"]
    r = client.post("/equipment", headers=admin, json={"name": "Oxygen concentrator 2", "category": "Oxygen concentrator",
                                                       "location": "Paediatric ward", "last_service_date": _days(-80),
                                                       "service_interval_days": 90})
    assert r.status_code == 201 and r.json()["next_service_date"] == _days(10) and r.json()["service_state"] == "Due soon"
    eid = r.json()["equipment_id"]
    assert client.post("/equipment", headers=nurse, json={"name": "Generator"}).status_code == 403
    fault = client.post(f"/equipment/{eid}/faults", headers=nurse, json={"description": "Alarm sounds, low flow"})
    assert fault.status_code == 201 and fault.json()["reported_by_name"] == "Nurse Bangura"
    listed = client.get("/equipment", headers=nurse).json()
    assert listed["equipment"][0]["status"] == "Faulty" and listed["summary"]["open_faults"] == 1
    assert "Fault reported: Oxygen concentrator 2" in _titles(client, admin)
    fixed = client.post(f"/equipment/{eid}/service", headers=admin, json={"kind": "Service", "description": "Filter replaced"})
    assert fixed.status_code == 201
    body = fixed.json()
    assert body["status"] == "Working" and body["open_faults"] == 0 and body["next_service_date"] == _days(90)
    assert [e["kind"] for e in body["events"]] == ["Service", "Fault"]


# ── Tenancy ─────────────────────────────────────────────────────────────────
def test_other_hospitals_see_nothing(client, team, hospital_b):
    admin = team["admin"]["h"]
    shift = client.post("/rota/shifts", headers=admin, json={"user_id": team["nurse_a"]["user_id"], "dates": [_today()],
                                                             "shift_type": "Day"}).json()["shifts"][0]["shift_id"]
    client.post("/wards", headers=admin, json={"name": "Medical Ward", "beds": 2})
    client.post("/equipment", headers=admin, json={"name": "Generator"})
    other = hospital_b.admin
    assert client.get("/rota", headers=other).json()["shifts"] == []
    assert client.put(f"/rota/shifts/{shift}", headers=other, json={"status": "Cancelled"}).status_code == 404
    assert client.get("/wards/board", headers=other).json()["wards"] == []
    assert client.get("/equipment", headers=other).json()["equipment"] == []
    # Staff of another hospital cannot be put on this rota.
    b_nurse = hospital_b.add_staff("NURSE")
    assert client.post("/rota/shifts", headers=admin, json={"user_id": b_nurse["user_id"], "dates": [_today()],
                                                            "shift_type": "Day"}).status_code == 404


def test_admin_sets_hospital_details_used_on_documents(client, hospital_a, hospital_b):
    admin = hospital_a.admin
    r = client.put("/admin/hospital", headers=admin, json={
        "name": "Hospital A", "address": "12 Main Road, Bo", "phone": "+23276000000", "email": None})
    assert r.status_code == 200, r.text
    assert client.get("/admin/hospital", headers=admin).json()["address"] == "12 Main Road, Bo"
    # Another hospital's admin sees their own hospital only; staff cannot change it.
    assert client.get("/admin/hospital", headers=hospital_b.admin).json()["address"] is None
    nurse = hospital_a.staff_headers("NURSE")
    assert client.put("/admin/hospital", headers=nurse, json={"name": "X"}).status_code == 403
