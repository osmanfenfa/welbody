"""Training courses: building a course (modules, parts, quizzes), Cloudinary signatures, who gets
it, the progression rules (order, locks, opening before done, video watch time, quiz attempts and
time limits, prerequisites, scheduled modules), the completion rules (share done, modules, quizzes,
practical sign-off, approval), certificates (number, verification, revoking) and privacy."""
import io
import zipfile
from datetime import date, datetime, timedelta

import pytest

from app.api import training as training_api
from app.core.config import settings
from app.services import cloudinary_service as cloud
from app.services import notification_service
from app.services import training_rules

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def _pptx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("ppt/presentation.xml", "<p:presentation/>")
    return buf.getvalue()


@pytest.fixture
def team(client, hospital_a):
    h = hospital_a
    people = {"nurse": h.add_staff("NURSE", "Nurse Bangura"), "nurse_b": h.add_staff("NURSE", "Nurse Koroma"),
              "doctor": h.add_staff("DOCTOR", "Dr Sesay"), "pharmacist": h.add_staff("PHARMACIST", "Mariama Pharmacy")}
    out = {k: {**v, "h": h.login(v["username"])} for k, v in people.items()}
    out["admin"] = {"h": h.admin}
    return out


@pytest.fixture
def cloudinary(monkeypatch):
    monkeypatch.setattr(settings, "CLOUDINARY_URL", "cloudinary://123456:test-secret@demo-cloud")
    deleted = []
    monkeypatch.setattr(cloud, "delete", lambda kind, public_id: deleted.append((kind, public_id)))
    return deleted


def _course(client, admin, **extra):
    body = {"title": "Infection prevention and control", "description": "Hand hygiene and PPE",
            "audience": ["NURSE"], "mandatory": True, "due_days": 14, "validity_months": 24}
    body.update(extra)
    r = client.post("/training/courses", headers=admin, json=body)
    assert r.status_code == 201, r.text
    return r.json()["course_id"]


def _first_module(client, admin, cid):
    return client.get(f"/training/courses/{cid}", headers=admin).json()["modules"][0]["module_id"]


def _module(client, admin, cid, title, **extra):
    r = client.post(f"/training/courses/{cid}/modules", headers=admin, json={"title": title, **extra})
    assert r.status_code == 201, r.text
    return r.json()["module_id"]


def _upload(client, admin, cid, data, title="Guide", filename="guide.pdf", **params):
    return client.post(f"/training/courses/{cid}/materials/file", headers={**admin, "Content-Type": "application/octet-stream"},
                       params={"title": title, "filename": filename, **params}, content=data)


def _text(client, admin, cid, module_id, title, **extra):
    r = client.post(f"/training/courses/{cid}/materials/text", headers=admin,
                    json={"title": title, "body": f"Read about {title}.", "module_id": module_id, **extra})
    assert r.status_code == 201, r.text
    return r.json()["material_id"]


def _quiz(client, admin, cid, module_id=None, **extra):
    r = client.post(f"/training/courses/{cid}/assessments", headers=admin,
                    json={"title": "Module quiz" if module_id else "Final assessment", "module_id": module_id,
                          "pass_mark": 100, "shuffle_options": False, **extra})
    assert r.status_code == 201, r.text
    aid = r.json()["assessment_id"]
    q1 = client.post(f"/training/assessments/{aid}/questions", headers=admin, json={
        "kind": "single", "text": "How long should you rub your hands?", "options": ["5 seconds", "20 seconds"],
        "correct": [1], "explanation": "At least 20 seconds."})
    q2 = client.post(f"/training/assessments/{aid}/questions", headers=admin, json={
        "kind": "true_false", "text": "Gloves replace hand washing.", "correct": [1]})
    assert q1.status_code == q2.status_code == 201, (q1.text, q2.text)
    return aid, {q1.json()["question_id"]: [1], q2.json()["question_id"]: [1]}


def _titles(client, headers):
    return [n["title"] for n in client.get("/notifications", headers=headers).json()["notifications"]]


def _go(client, h, eid, mid):
    """Open a part, then mark it done."""
    assert client.post(f"/training/enrolments/{eid}/materials/{mid}/open", headers=h).status_code == 200
    r = client.post(f"/training/enrolments/{eid}/materials/{mid}/done", headers=h)
    assert r.status_code == 200, r.text


def _take(client, h, eid, aid, answers):
    start = client.post(f"/training/enrolments/{eid}/assessments/{aid}/start", headers=h)
    assert start.status_code == 200, start.text
    r = client.post(f"/training/attempts/{start.json()['attempt_id']}/submit", headers=h, json={"answers": answers})
    assert r.status_code == 200, r.text
    return r.json()


def test_admin_builds_course_and_nurses_finish_it(client, team, cloudinary, monkeypatch):
    monkeypatch.setattr(training_rules, "WATCH_SHARE", 0)
    admin, nurse = team["admin"]["h"], team["nurse"]
    cid = _course(client, admin)
    assert client.post(f"/training/courses/{cid}/publish", headers=admin).status_code == 422  # nothing in it yet

    pdf = _upload(client, admin, cid, PDF, "Hand hygiene guide")
    assert pdf.status_code == 201 and pdf.json()["kind"] == "pdf" and pdf.json()["module_id"]
    ppt = _upload(client, admin, cid, _pptx(), "PPE slides", "ppe.pptx")
    assert ppt.status_code == 201 and ppt.json()["kind"] == "ppt" and ppt.json()["filename"] == "ppe.pptx"
    assert _upload(client, admin, cid, b"MZ\x90\x00 not a document").status_code == 400

    # A video uploaded to Cloudinary: only a genuine, signed upload in this hospital's folder is accepted.
    sig = client.post("/training/media/signature", headers=admin, json={"kind": "video"}).json()
    assert sig["folder"].endswith("/training") and sig["api_key"] == "123456" and "test-secret" not in str(sig)
    assert sig["signature"] == cloud._sign({"folder": sig["folder"], "timestamp": sig["timestamp"],
                                            "allowed_formats": sig["allowed_formats"]}, "test-secret")
    audio = client.post("/training/media/signature", headers=admin, json={"kind": "audio"}).json()
    assert audio["upload_url"].endswith("/video/upload") and "mp3" in audio["allowed_formats"]
    public_id = f"{sig['folder']}/handwash"
    good = {"kind": "video", "title": "Handwashing video", "public_id": public_id, "version": "1712345678",
            "signature": cloud._sign({"public_id": public_id, "version": "1712345678"}, "test-secret"),
            "format": "mp4", "duration": 95.4}
    assert client.post(f"/training/courses/{cid}/materials/media", headers=admin,
                       json={**good, "signature": "0" * 40}).status_code == 400
    elsewhere = "welbody/HOSP-OTHER/training/x"
    assert client.post(f"/training/courses/{cid}/materials/media", headers=admin, json={
        **good, "public_id": elsewhere,
        "signature": cloud._sign({"public_id": elsewhere, "version": "1712345678"}, "test-secret")}).status_code == 400
    video = client.post(f"/training/courses/{cid}/materials/media", headers=admin, json=good)
    assert video.status_code == 201, video.text
    assert video.json()["url"].startswith("https://res.cloudinary.com/demo-cloud/video/upload/")
    assert video.json()["duration_seconds"] == 95
    assert client.post(f"/training/courses/{cid}/materials/link", headers=admin,
                       json={"title": "WHO page", "url": "http://example.org"}).status_code == 422

    r = client.post(f"/training/courses/{cid}/publish", headers=admin)
    assert r.status_code == 200 and r.json()["newly_enrolled"] == 2  # both nurses, not the doctor
    assert "Required training: Infection prevention and control" in _titles(client, nurse["h"])
    assert client.get("/training/mine", headers=team["doctor"]["h"]).json()["training"] == []

    mine = client.get("/training/mine", headers=nurse["h"]).json()["training"]
    assert len(mine) == 1 and mine[0]["state"] == "Not started" and mine[0]["materials_total"] == 3
    course = client.get(f"/training/mine/{cid}", headers=nurse["h"]).json()
    eid = course["enrolment_id"]
    parts = course["modules"][0]["parts"]
    assert [m["kind"] for m in parts] == ["pdf", "ppt", "video"]
    assert [p["locked"] is None for p in parts] == [True, False, False]   # strict order

    # Documents open only for people given the course, and only once that part is open to them.
    doc_id, ppt_id = parts[0]["material_id"], parts[1]["material_id"]
    f = client.get(f"/training/materials/{doc_id}/file", headers=nurse["h"])
    assert f.status_code == 200 and f.content == PDF and f.headers["content-type"] == "application/pdf"
    assert client.get(f"/training/materials/{ppt_id}/file", headers=nurse["h"]).status_code == 423
    assert client.get(f"/training/materials/{doc_id}/file", headers=team["doctor"]["h"]).status_code == 404

    assert client.post(f"/training/enrolments/{eid}/complete", headers=nurse["h"]).status_code == 422
    for m in parts:
        _go(client, nurse["h"], eid, m["material_id"])
    # Someone else cannot tick off or finish this nurse's course.
    assert client.post(f"/training/enrolments/{eid}/complete", headers=team["nurse_b"]["h"]).status_code == 404
    done = client.post(f"/training/enrolments/{eid}/complete", headers=nurse["h"])
    assert done.status_code == 200 and done.json()["state"] == "Completed"

    # The finished course is now a Training record with an expiry, and a numbered certificate.
    creds = client.get("/credentials/mine", headers=nurse["h"]).json()["credentials"]
    record = next(c for c in creds if c["name"] == "Infection prevention and control")
    assert record["kind"] == "Training" and record["expires_on"][:4] == str(date.today().year + 2)
    assert record["number"].startswith(f"TRN-{date.today().year}-")
    cert = client.get(f"/credentials/{record['credential_id']}/pdf", headers=nurse["h"])
    assert cert.status_code == 200 and cert.content.startswith(b"%PDF")

    detail = client.get(f"/training/courses/{cid}", headers=admin).json()
    states = {e["staff_name"]: e["state"] for e in detail["enrolments"]}
    assert states == {"Nurse Bangura": "Completed", "Nurse Koroma": "Not started"}
    listed = client.get("/training/courses", headers=admin).json()["courses"][0]
    assert (listed["enrolled"], listed["completed"], listed["materials"], listed["modules"]) == (2, 1, 3, 1)

    # Finished courses cannot be deleted (archive keeps the records); a draft can, with its videos.
    assert client.delete(f"/training/courses/{cid}", headers=admin).status_code == 409
    assert client.post(f"/training/courses/{cid}/archive", headers=admin).json()["status"] == "Archived"
    draft = _course(client, admin, title="Draft course")
    client.post(f"/training/courses/{draft}/materials/media", headers=admin, json=good)
    assert client.delete(f"/training/courses/{draft}", headers=admin).status_code == 204
    assert ("video", public_id) in cloudinary


def test_progression_rules_are_enforced(client, team, monkeypatch):
    admin, h = team["admin"]["h"], team["nurse"]["h"]
    cid = _course(client, admin, audience=["NURSE"])
    m1 = _first_module(client, admin, cid)
    a, b = _text(client, admin, cid, m1, "Hand hygiene"), _text(client, admin, cid, m1, "Gloves")
    extra = _text(client, admin, cid, m1, "Further reading", mandatory=False)
    quiz, right = _quiz(client, admin, cid, m1, max_attempts=2)
    m2 = _module(client, admin, cid, "Sharps", unlock="after_previous")
    c = _text(client, admin, cid, m2, "Sharps bins")
    hidden = _module(client, admin, cid, "Not ready", status="Draft")
    _text(client, admin, cid, hidden, "Draft part")
    final, final_right = _quiz(client, admin, cid, None, time_limit_minutes=10)
    assert client.post(f"/training/courses/{cid}/publish", headers=admin).status_code == 200
    eid = client.get(f"/training/mine/{cid}", headers=h).json()["enrolment_id"]

    view = client.get(f"/training/mine/{cid}", headers=h).json()
    assert [m["title"] for m in view["modules"]] == ["Module 1", "Sharps"]   # drafts are not shown
    assert view["modules"][1]["locked"] == 'Finish "Module 1" first.'
    assert view["modules"][0]["quizzes"][0]["blocked"] == "Finish this module's required parts first."
    assert view["final"][0]["blocked"] == "Finish every required module first."

    # A part must be opened before it is done, and parts come in order.
    r = client.post(f"/training/enrolments/{eid}/materials/{a}/done", headers=h)
    assert r.status_code == 423 and r.json()["detail"] == "Open it first."
    r = client.post(f"/training/enrolments/{eid}/materials/{b}/open", headers=h)
    assert r.status_code == 423 and r.json()["detail"] == 'Finish "Hand hygiene" first.'
    _go(client, h, eid, a)
    _go(client, h, eid, b)
    assert client.post(f"/training/enrolments/{eid}/materials/{c}/open", headers=h).status_code == 423  # module 2

    # The module quiz: wrong answers fail, attempts run out, the admin can give a fresh set.
    wrong = {q: [0] for q in right}
    first = _take(client, h, eid, quiz, wrong)
    assert first["passed"] is False and first["percent"] == 0 and first["attempts_left"] == 1
    assert first["review"][0]["explanation"] in ("At least 20 seconds.", None)
    _take(client, h, eid, quiz, wrong)
    r = client.post(f"/training/enrolments/{eid}/assessments/{quiz}/start", headers=h)
    assert r.status_code == 423 and "No attempts left" in r.json()["detail"]
    assert client.post(f"/training/enrolments/{eid}/assessments/{quiz}/reset", headers=admin).json()["cleared"] == 2
    start = client.post(f"/training/enrolments/{eid}/assessments/{quiz}/start", headers=h).json()
    assert {q["question_id"] for q in start["questions"]} == set(right)
    assert all("correct" not in q for q in start["questions"])               # answers never sent to the browser
    again = client.post(f"/training/enrolments/{eid}/assessments/{quiz}/start", headers=h).json()
    assert again["attempt_id"] == start["attempt_id"]                          # one open attempt at a time
    passed = client.post(f"/training/attempts/{start['attempt_id']}/submit", headers=h, json={"answers": right}).json()
    assert passed["passed"] is True and passed["percent"] == 100
    assert client.post(f"/training/attempts/{start['attempt_id']}/submit", headers=h, json={"answers": right}).status_code == 409

    # Module 2 is open now; the optional part is not needed.
    view = client.get(f"/training/mine/{cid}", headers=h).json()
    assert view["modules"][0]["complete"] is True and view["modules"][1]["locked"] is None
    _go(client, h, eid, c)
    r = client.post(f"/training/enrolments/{eid}/complete", headers=h)
    assert r.status_code == 422 and 'Pass "Final assessment"' in r.json()["detail"]

    # The final assessment is timed: an answer sent after the limit does not pass.
    start = client.post(f"/training/enrolments/{eid}/assessments/{final}/start", headers=h).json()
    assert 590 <= start["seconds_left"] <= 600
    later = datetime.utcnow() + timedelta(minutes=12)
    monkeypatch.setattr(training_api, "utcnow", lambda: later)
    late = client.post(f"/training/attempts/{start['attempt_id']}/submit", headers=h, json={"answers": final_right}).json()
    assert late["late"] is True and late["passed"] is False
    monkeypatch.undo()
    assert _take(client, h, eid, final, final_right)["passed"] is True

    view = client.get(f"/training/mine/{cid}", headers=h).json()
    assert view["ready"] is True and all(r["met"] for r in view["requirements"])
    assert view["percent"] == 100                       # of the required parts; "Further reading" not counted
    done = client.post(f"/training/enrolments/{eid}/complete", headers=h).json()
    assert done["state"] == "Completed" and done["final_score"] == 100
    assert extra  # the optional part was never opened

    # The admin sees the attempts and results.
    detail = client.get(f"/training/enrolments/{eid}", headers=admin).json()
    assert sorted(t["passed"] for t in detail["attempts"]) == [False, True, True]  # module quiz, late final, final


def test_video_cannot_be_ticked_before_it_could_be_watched(client, team, cloudinary, monkeypatch):
    admin, h = team["admin"]["h"], team["nurse"]["h"]
    cid = _course(client, admin)
    sig = client.post("/training/media/signature", headers=admin, json={"kind": "video"}).json()
    pid = f"{sig['folder']}/clip"
    vid = client.post(f"/training/courses/{cid}/materials/media", headers=admin, json={
        "kind": "video", "title": "Clip", "public_id": pid, "version": "1",
        "signature": cloud._sign({"public_id": pid, "version": "1"}, "test-secret"), "duration": 300}).json()
    client.post(f"/training/courses/{cid}/publish", headers=admin)
    eid = client.get(f"/training/mine/{cid}", headers=h).json()["enrolment_id"]
    client.post(f"/training/enrolments/{eid}/materials/{vid['material_id']}/open", headers=h)
    r = client.post(f"/training/enrolments/{eid}/materials/{vid['material_id']}/done", headers=h)
    assert r.status_code == 423 and r.json()["detail"].startswith("Watch it to the end first")
    later = datetime.utcnow() + timedelta(minutes=5)
    monkeypatch.setattr(training_api, "utcnow", lambda: later)
    assert client.post(f"/training/enrolments/{eid}/materials/{vid['material_id']}/done", headers=h).status_code == 200


def test_practical_approval_certificate_verification_and_revoking(client, team):
    admin, nurse = team["admin"]["h"], team["nurse"]
    cid = _course(client, admin, code="IPC", require_practical=True, require_approval=True,
                  signatory_name="Dr Kamara", signatory_title="Medical Superintendent")
    mid = _text(client, admin, cid, _first_module(client, admin, cid), "Steps")
    client.post(f"/training/courses/{cid}/publish", headers=admin)
    eid = client.get(f"/training/mine/{cid}", headers=nurse["h"]).json()["enrolment_id"]
    _go(client, nurse["h"], eid, mid)
    r = client.post(f"/training/enrolments/{eid}/complete", headers=nurse["h"])
    assert r.status_code == 422 and "Practical skills signed off" in r.json()["detail"]

    assert client.post(f"/training/enrolments/{eid}/practical", headers=nurse["h"],
                       json={"passed": True, "result": "Mine"}).status_code == 403
    client.post(f"/training/enrolments/{eid}/practical", headers=admin,
                json={"passed": True, "result": "Hand rub technique observed on ward 3, correct."})
    r = client.post(f"/training/enrolments/{eid}/complete", headers=nurse["h"])
    assert r.json()["state"] == "Awaiting approval"
    assert "Training to approve: Infection prevention and control" in _titles(client, admin)
    assert client.post(f"/training/enrolments/{eid}/materials/{mid}/open", headers=nurse["h"]).status_code == 409

    # Sent back, then finished again and approved.
    client.post(f"/training/enrolments/{eid}/return", headers=admin, json={"text": "Retake the practical first."})
    assert client.get(f"/training/mine/{cid}", headers=nurse["h"]).json()["state"] == "In progress"
    client.post(f"/training/enrolments/{eid}/complete", headers=nurse["h"])
    approved = client.post(f"/training/enrolments/{eid}/approve", headers=admin)
    assert approved.status_code == 200 and approved.json()["state"] == "Completed"

    cert = client.get(f"/training/mine/{cid}", headers=nurse["h"]).json()["certificate"]
    assert cert["number"].startswith(f"IPC-{date.today().year}-") and cert["status"] == "Active"
    code = cert["verify_url"].rsplit("/", 1)[1]
    assert cert["verify_url"].startswith(settings.PUBLIC_APP_URL + "/verify/")
    public = client.get(f"/training/verify/{code}")                 # no sign-in needed
    assert public.status_code == 200 and public.json()["state"] == "Valid"
    assert public.json()["staff_name"] == "Nurse Bangura" and public.json()["hospital_name"] == "Hospital A"
    assert client.get("/training/verify/not-a-real-code-123").status_code == 404
    pdf = client.get(f"/credentials/{cert['credential_id']}/pdf", headers=nurse["h"])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    r = client.post(f"/training/certificates/{cert['certificate_id']}/revoke", headers=admin,
                    json={"reason": "Issued to the wrong person"})
    assert r.json()["status"] == "Revoked"
    assert client.get(f"/training/verify/{code}").json()["state"] == "Revoked"
    record = next(c for c in client.get("/credentials/mine", headers=nurse["h"]).json()["credentials"]
                  if c["credential_id"] == cert["credential_id"])
    assert record["expires_on"] < date.today().isoformat()


def test_prerequisites_schedule_and_who_gets_it(client, team, hospital_a):
    admin, nurse = team["admin"]["h"], team["nurse"]["h"]
    basic = _course(client, admin, title="Basic life support")
    _text(client, admin, basic, _first_module(client, admin, basic), "CPR")
    client.post(f"/training/courses/{basic}/publish", headers=admin)

    soon = (date.today() + timedelta(days=5)).isoformat()
    advanced = _course(client, admin, title="Advanced life support", prerequisites=[basic])
    m1 = _first_module(client, admin, advanced)
    _text(client, admin, advanced, m1, "Rhythms")
    later = _module(client, admin, advanced, "Week 2", unlock="scheduled", opens_on=soon)
    _text(client, admin, advanced, later, "Drugs")
    client.post(f"/training/courses/{advanced}/publish", headers=admin)
    view = client.get(f"/training/mine/{advanced}", headers=nurse).json()
    assert view["locked"] == "Complete these courses first: Basic life support."
    assert view["requirements"][0] == {"key": "prerequisites", "label": "Prerequisite courses completed", "met": False}

    eid = client.get(f"/training/mine/{basic}", headers=nurse).json()["enrolment_id"]
    _go(client, nurse, eid, client.get(f"/training/mine/{basic}", headers=nurse).json()["modules"][0]["parts"][0]["material_id"])
    client.post(f"/training/enrolments/{eid}/complete", headers=nurse)
    view = client.get(f"/training/mine/{advanced}", headers=nurse).json()
    assert view["locked"] is None and view["modules"][1]["locked"] == f"Opens on {soon}."

    # A course not started yet cannot be opened.
    future = _course(client, admin, title="Next year", starts_on=(date.today() + timedelta(days=30)).isoformat())
    _text(client, admin, future, _first_module(client, admin, future), "Intro")
    client.post(f"/training/courses/{future}/publish", headers=admin)
    assert client.get(f"/training/mine/{future}", headers=nurse).json()["locked"].startswith("This course starts on")

    # Everyone, a department, and the enrolment deadline.
    dept = client.post("/departments", headers=admin, json={"name": "Maternity", "code": "MAT"}).json()["department_id"]
    csv = b"Full name,Role,Department\nMidwife Conteh,NURSE,Maternity\n"
    imported = client.post("/admin/staff-import", headers={**admin, "Content-Type": "application/octet-stream"},
                           params={"dry_run": "false", "filename": "staff.csv"}, content=csv)
    assert imported.status_code == 200, imported.text
    for_dept = _course(client, admin, title="Maternity only", audience=[], departments=[dept])
    _text(client, admin, for_dept, _first_module(client, admin, for_dept), "Partograph")
    assert client.post(f"/training/courses/{for_dept}/publish", headers=admin).json()["newly_enrolled"] == 1
    for_all = _course(client, admin, title="Data protection", audience=[], all_staff=True)
    _text(client, admin, for_all, _first_module(client, admin, for_all), "Privacy")
    assert client.post(f"/training/courses/{for_all}/publish", headers=admin).json()["newly_enrolled"] == 5
    closed = _course(client, admin, title="Closed", audience=[], enrol_by=(date.today() - timedelta(days=1)).isoformat())
    _text(client, admin, closed, _first_module(client, admin, closed), "Intro")
    client.post(f"/training/courses/{closed}/publish", headers=admin)
    r = client.post(f"/training/courses/{closed}/assign", headers=admin, json={"user_ids": [team["doctor"]["user_id"]]})
    assert r.status_code == 422 and "Enrolment closed" in r.json()["detail"]


def test_publishing_needs_questions_in_required_quizzes(client, team):
    admin = team["admin"]["h"]
    cid = _course(client, admin)
    m1 = _first_module(client, admin, cid)
    _text(client, admin, cid, m1, "Reading")
    aid = client.post(f"/training/courses/{cid}/assessments", headers=admin,
                      json={"title": "Check", "module_id": m1}).json()["assessment_id"]
    r = client.post(f"/training/courses/{cid}/publish", headers=admin)
    assert r.status_code == 422 and '"Check" has no questions' in r.json()["detail"]
    bad = client.post(f"/training/assessments/{aid}/questions", headers=admin,
                      json={"kind": "single", "text": "Pick", "options": ["a", "b"], "correct": [0, 1]})
    assert bad.status_code == 422
    client.post(f"/training/assessments/{aid}/questions", headers=admin,
                json={"kind": "multiple", "text": "Pick both", "options": ["a", "b", "c"], "correct": [0, 1]})
    assert client.post(f"/training/courses/{cid}/publish", headers=admin).status_code == 200


def test_new_staff_get_role_courses_and_reminders(client, team, hospital_a):
    admin = team["admin"]["h"]
    cid = _course(client, admin, audience=["DOCTOR"], due_days=3)
    client.post(f"/training/courses/{cid}/materials/link", headers=admin,
                json={"title": "Sepsis guideline", "url": "https://www.who.int/"})
    client.post(f"/training/courses/{cid}/publish", headers=admin)
    newcomer = hospital_a.add_staff("DOCTOR", "Dr New")
    h = hospital_a.login(newcomer["username"])
    mine = client.get("/training/mine", headers=h).json()["training"]
    assert [t["course"]["title"] for t in mine] == ["Infection prevention and control"]
    notification_service.reset()
    assert any(t.startswith("Training due soon") for t in _titles(client, h))
    # Named people as well as the audience.
    r = client.post(f"/training/courses/{cid}/assign", headers=admin, json={"user_ids": [team["pharmacist"]["user_id"]]})
    assert r.json()["newly_enrolled"] == 1


def test_training_permissions_and_hospital_isolation(client, team, hospital_b, cloudinary):
    admin, nurse = team["admin"]["h"], team["nurse"]["h"]
    cid = _course(client, admin)
    assert client.post("/training/courses", headers=nurse, json={"title": "Mine"}).status_code == 403
    assert client.get("/training/courses", headers=nurse).status_code == 403
    assert client.post("/training/media/signature", headers=nurse, json={"kind": "video"}).status_code == 403
    assert client.get("/training/mine", headers=admin).status_code == 403
    other_admin = hospital_b.admin
    assert client.get(f"/training/courses/{cid}", headers=other_admin).status_code == 404
    assert client.post(f"/training/courses/{cid}/modules", headers=other_admin, json={"title": "Mine"}).status_code == 404
    sig = client.post("/training/media/signature", headers=other_admin, json={"kind": "image"}).json()
    assert hospital_b.hospital_id in sig["folder"]


def test_signature_needs_cloudinary_configured(client, team, monkeypatch):
    monkeypatch.setattr(settings, "CLOUDINARY_URL", "")
    r = client.post("/training/media/signature", headers=team["admin"]["h"], json={"kind": "video"})
    assert r.status_code == 503 and "CLOUDINARY_URL" in r.json()["detail"]
