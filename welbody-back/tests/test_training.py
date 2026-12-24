"""Training courses: building a course, Cloudinary signatures, enrolment by role, progress,
completion into a Training record with a certificate, and privacy between staff and hospitals."""
import io
import zipfile
from datetime import date

import pytest

from app.core.config import settings
from app.services import cloudinary_service as cloud
from app.services import notification_service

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


def _upload(client, admin, cid, data, title="Guide", filename="guide.pdf"):
    return client.post(f"/training/courses/{cid}/materials/file", headers={**admin, "Content-Type": "application/octet-stream"},
                       params={"title": title, "filename": filename}, content=data)


def _titles(client, headers):
    return [n["title"] for n in client.get("/notifications", headers=headers).json()["notifications"]]


def test_admin_builds_course_and_nurses_finish_it(client, team, cloudinary):
    admin, nurse = team["admin"]["h"], team["nurse"]
    cid = _course(client, admin)
    assert client.post(f"/training/courses/{cid}/publish", headers=admin).status_code == 422  # nothing in it yet

    pdf = _upload(client, admin, cid, PDF, "Hand hygiene guide")
    assert pdf.status_code == 201 and pdf.json()["kind"] == "pdf"
    ppt = _upload(client, admin, cid, _pptx(), "PPE slides", "ppe.pptx")
    assert ppt.status_code == 201 and ppt.json()["kind"] == "ppt" and ppt.json()["filename"] == "ppe.pptx"
    assert _upload(client, admin, cid, b"MZ\x90\x00 not a document").status_code == 400

    # A video uploaded to Cloudinary: only a genuine, signed upload in this hospital's folder is accepted.
    sig = client.post("/training/media/signature", headers=admin, json={"kind": "video"}).json()
    assert sig["folder"].endswith("/training") and sig["api_key"] == "123456" and "test-secret" not in str(sig)
    assert sig["signature"] == cloud._sign({"folder": sig["folder"], "timestamp": sig["timestamp"],
                                            "allowed_formats": sig["allowed_formats"]}, "test-secret")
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
    assert [m["kind"] for m in course["materials"]] == ["pdf", "ppt", "video"]

    # Documents open only for people given the course.
    doc_id = course["materials"][0]["material_id"]
    f = client.get(f"/training/materials/{doc_id}/file", headers=nurse["h"])
    assert f.status_code == 200 and f.content == PDF and f.headers["content-type"] == "application/pdf"
    assert client.get(f"/training/materials/{doc_id}/file", headers=team["doctor"]["h"]).status_code == 404

    assert client.post(f"/training/enrolments/{eid}/complete", headers=nurse["h"]).status_code == 422
    for m in course["materials"]:
        assert client.post(f"/training/enrolments/{eid}/materials/{m['material_id']}/done", headers=nurse["h"]).status_code == 200
    # Someone else cannot tick off or finish this nurse's course.
    assert client.post(f"/training/enrolments/{eid}/complete", headers=team["nurse_b"]["h"]).status_code == 404
    done = client.post(f"/training/enrolments/{eid}/complete", headers=nurse["h"])
    assert done.status_code == 200 and done.json()["state"] == "Completed"

    # The finished course is now a Training record with an expiry, and a certificate.
    creds = client.get("/credentials/mine", headers=nurse["h"]).json()["credentials"]
    record = next(c for c in creds if c["name"] == "Infection prevention and control")
    assert record["kind"] == "Training" and record["expires_on"][:4] == str(date.today().year + 2)
    cert = client.get(f"/credentials/{record['credential_id']}/pdf", headers=nurse["h"])
    assert cert.status_code == 200 and cert.content.startswith(b"%PDF")

    detail = client.get(f"/training/courses/{cid}", headers=admin).json()
    states = {e["staff_name"]: e["state"] for e in detail["enrolments"]}
    assert states == {"Nurse Bangura": "Completed", "Nurse Koroma": "Not started"}
    listed = client.get("/training/courses", headers=admin).json()["courses"][0]
    assert (listed["enrolled"], listed["completed"], listed["materials"]) == (2, 1, 3)

    # Finished courses cannot be deleted (archive keeps the records); a draft can, with its videos.
    assert client.delete(f"/training/courses/{cid}", headers=admin).status_code == 409
    assert client.post(f"/training/courses/{cid}/archive", headers=admin).json()["status"] == "Archived"
    draft = _course(client, admin, title="Draft course")
    client.post(f"/training/courses/{draft}/materials/media", headers=admin, json=good)
    assert client.delete(f"/training/courses/{draft}", headers=admin).status_code == 204
    assert ("video", public_id) in cloudinary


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
    sig = client.post("/training/media/signature", headers=other_admin, json={"kind": "image"}).json()
    assert hospital_b.hospital_id in sig["folder"]


def test_signature_needs_cloudinary_configured(client, team, monkeypatch):
    monkeypatch.setattr(settings, "CLOUDINARY_URL", "")
    r = client.post("/training/media/signature", headers=team["admin"]["h"], json={"kind": "video"})
    assert r.status_code == 503 and "CLOUDINARY_URL" in r.json()["detail"]
