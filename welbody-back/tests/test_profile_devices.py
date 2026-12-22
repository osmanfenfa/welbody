"""Staff contact details and photo, ID cards, ID-card sign-in on new devices, medicine bulk upload."""
import csv
import io
from datetime import datetime

import pytest
from openpyxl import Workbook, load_workbook
from PIL import Image

from app.services import badge_service
from tests.conftest import PASSWORD

LOGIN_URL = "https://welbody.example.org"


def _png(width=900, height=1200, color=(30, 120, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def secrets_issued(monkeypatch):
    issued = []

    def fake_token(_n):
        issued.append(f"test-badge-secret-{len(issued):04d}-padding-padding")
        return issued[-1]

    monkeypatch.setattr(badge_service.secrets, "token_urlsafe", fake_token)
    return issued


def _print_card(client, hospital, user_id, issued) -> str:
    r = client.post("/admin/badges/cards", headers=hospital.admin, json={"user_ids": [user_id], "login_url": LOGIN_URL})
    assert r.status_code == 200, r.text
    return issued[-1]


def _badge(client, token, password=None):
    body = {"token": token}
    if password is not None:
        body["password"] = password
    return client.post("/auth/badge-login", json=body)


def _sign_out_keep_device(client):
    client.cookies.delete("wb_refresh")


# ── ID-card sign-in on a new device ─────────────────────────────────────────
def test_card_on_new_device_asks_for_password_once(client, hospital_a, secrets_issued):
    nurse = hospital_a.add_staff("NURSE", "Nurse Bangura")
    client.cookies.clear()
    token = _print_card(client, hospital_a, nurse["user_id"], secrets_issued)

    r = _badge(client, token)
    assert r.status_code == 428
    assert r.json()["detail"]["code"] == "password_required"
    assert r.json()["detail"]["name"] == "Nurse Bangura"
    assert "wb_refresh" not in client.cookies  # no session was started

    assert _badge(client, token, "wrong-password-123").status_code == 401
    ok = _badge(client, token, PASSWORD)
    assert ok.status_code == 200 and ok.json()["user_id"] == nurse["user_id"]
    assert client.cookies.get("wb_device")

    _sign_out_keep_device(client)
    assert _badge(client, token).status_code == 200  # same browser: card alone is enough

    device = client.cookies.get("wb_device")
    client.cookies.clear()  # another browser
    assert _badge(client, token).status_code == 428
    client.cookies.set("wb_device", device, path="/auth")
    assert _badge(client, token).status_code == 200


def test_password_sign_in_trusts_the_device_for_that_person_only(client, hospital_a, secrets_issued):
    nurse = hospital_a.add_staff("NURSE")
    doctor = hospital_a.add_staff("DOCTOR")
    client.cookies.clear()
    nurse_card = _print_card(client, hospital_a, nurse["user_id"], secrets_issued)
    doctor_card = _print_card(client, hospital_a, doctor["user_id"], secrets_issued)

    assert client.post("/auth/login", json={"username": nurse["username"], "password": PASSWORD}).status_code == 200
    _sign_out_keep_device(client)
    assert _badge(client, nurse_card).status_code == 200
    _sign_out_keep_device(client)
    assert _badge(client, doctor_card).status_code == 428  # the doctor has not used this browser

    # A shared ward tablet: once the doctor confirms their password, both cards work on it.
    assert _badge(client, doctor_card, PASSWORD).status_code == 200
    _sign_out_keep_device(client)
    assert _badge(client, nurse_card).status_code == 200
    _sign_out_keep_device(client)
    assert _badge(client, doctor_card).status_code == 200


def test_password_reset_makes_every_device_ask_again(client, hospital_a, secrets_issued):
    nurse = hospital_a.add_staff("NURSE")
    client.cookies.clear()
    token = _print_card(client, hospital_a, nurse["user_id"], secrets_issued)
    assert _badge(client, token, PASSWORD).status_code == 200
    _sign_out_keep_device(client)

    r = client.put(f"/admin/users/{nurse['user_id']}", headers=hospital_a.admin, json={"password": "a-brand-new-pass"})
    assert r.status_code == 200
    assert _badge(client, token).status_code == 428
    assert _badge(client, token, PASSWORD).status_code == 401
    assert _badge(client, token, "a-brand-new-pass").status_code == 200


def test_card_password_attempts_count_towards_lockout(client, hospital_a, secrets_issued):
    nurse = hospital_a.add_staff("NURSE")
    client.cookies.clear()
    token = _print_card(client, hospital_a, nurse["user_id"], secrets_issued)
    codes = [_badge(client, token, "wrong-password-123").status_code for _ in range(6)]
    assert codes[-1] == 429
    assert _badge(client, token, PASSWORD).status_code == 429


def test_a_bad_card_never_reaches_the_password_step(client, hospital_a):
    r = _badge(client, "not-a-real-card-secret-at-all", PASSWORD)
    assert r.status_code == 401


# ── Staff contact details and photo ─────────────────────────────────────────
def test_staff_contact_details_are_saved_and_can_be_cleared(client, hospital_a):
    r = client.post("/admin/users", headers=hospital_a.admin, json={
        "username": "nurse_contact", "password": PASSWORD, "role": "NURSE", "full_name": "Kadiatu Sesay",
        "email": "", "phone": " +232 76 000 111 ", "address": "4 Hospital Road, Bo",
    })
    assert r.status_code == 201, r.text
    user = r.json()
    assert user["phone"] == "+232 76 000 111" and user["address"] == "4 Hospital Road, Bo" and user["email"] is None

    r = client.put(f"/admin/users/{user['user_id']}", headers=hospital_a.admin, json={"phone": "", "full_name": "K. Sesay"})
    assert r.status_code == 200
    assert r.json()["phone"] is None and r.json()["address"] == "4 Hospital Road, Bo"


def test_staff_photo_upload_is_reencoded_and_scoped(client, hospital_a, hospital_b):
    nurse = hospital_a.add_staff("NURSE")
    url = f"/admin/users/{nurse['user_id']}/photo"

    r = client.put(url, headers={**hospital_a.admin, "Content-Type": "image/png"}, content=_png())
    assert r.status_code == 200, r.text
    assert r.json()["photo_updated_at"]

    photo = client.get(url, headers=hospital_a.admin)
    assert photo.status_code == 200 and photo.headers["content-type"] == "image/jpeg"
    with Image.open(io.BytesIO(photo.content)) as img:
        assert img.format == "JPEG" and img.size == (480, 600)

    bad = client.put(url, headers={**hospital_a.admin, "Content-Type": "image/png"}, content=b"<script>not an image</script>")
    assert bad.status_code == 400

    assert client.get(url, headers=hospital_b.admin).status_code == 404
    doctor = hospital_a.staff_headers("DOCTOR")
    assert client.put(url, headers={**doctor, "Content-Type": "image/png"}, content=_png()).status_code == 403

    assert client.delete(url, headers=hospital_a.admin).status_code == 204
    assert client.get(url, headers=hospital_a.admin).status_code == 404
    listed = {u["user_id"]: u for u in client.get("/admin/users", headers=hospital_a.admin).json()["users"]}
    assert listed[nurse["user_id"]]["photo_updated_at"] is None


def test_staff_card_includes_photo_phone_and_address(client, hospital_a):
    r = client.post("/admin/users", headers=hospital_a.admin, json={
        "username": "card_nurse", "password": PASSWORD, "role": "NURSE", "full_name": "Card Nurse",
        "phone": "+232 30 555 777", "address": "9 Main Street, Makeni",
    })
    nurse_id = r.json()["user_id"]
    client.put(f"/admin/users/{nurse_id}/photo", headers={**hospital_a.admin, "Content-Type": "image/png"}, content=_png())
    listed = {s["user_id"]: s for s in client.get("/admin/badges", headers=hospital_a.admin).json()["staff"]}
    assert listed[nurse_id]["has_photo"] and listed[nurse_id]["phone"] == "+232 30 555 777"

    pdf = client.post("/admin/badges/cards", headers=hospital_a.admin,
                      json={"user_ids": [nurse_id], "login_url": LOGIN_URL})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert b"/Subtype /Image" in pdf.content  # the photo is embedded


def test_patient_card_prints_with_address(client, hospital_a):
    triage = hospital_a.staff_headers("TRIAGE")
    r = client.post("/triage/patients/register", headers=triage, json={
        "first_name": "Isatu", "last_name": "Bah", "gender": "female", "complaints": "fever",
        "priority": "urgent", "address": "14 Hangha Road, Kenema",
    })
    assert r.status_code == 201, r.text
    card = client.get(f"/triage/patients/{r.json()['patient_id']}/id-card", headers=triage)
    assert card.status_code == 200 and card.content.startswith(b"%PDF")


# ── Medicine bulk upload ────────────────────────────────────────────────────
def _csv(rows) -> bytes:
    out = io.StringIO()
    csv.writer(out).writerows(rows)
    return out.getvalue().encode("utf-8")


def _import(client, headers, data, **params):
    return client.post("/pharmacy/drug-import", headers={**headers, "Content-Type": "text/csv"},
                       content=data, params=params)


def test_bulk_upload_checks_first_then_imports_valid_rows(client, hospital_a):
    pharmacist = hospital_a.staff_headers("PHARMACIST")
    client.post("/pharmacy/drugs", headers=pharmacist, json={
        "name": "Paracetamol", "strength": "500mg", "formulation": "tablet", "quantity_in_stock": 100})
    data = _csv([
        ["Drug name", "Strength", "Form", "Qty", "Reorder level", "Expiry", "Shelf", "Colour"],
        ["Paracetamol", "500 MG", "Tablet", "50", "20", "30/06/2027", "A1", "white"],   # existing: add stock
        ["Amoxicillin", "250mg", "capsule", "200", "", "2027-01-31", "A2", ""],          # new
        ["", "10mg", "tablet", "5", "", "", "", ""],                                     # no name
        ["Ibuprofen", "400mg", "tablet", "-3", "", "", "", ""],                          # bad quantity
        ["Amoxicillin", "250mg", "Capsule", "10", "", "", "", ""],                       # duplicate row
        ["ORS", "", "sachet", "", "", "next year", "", ""],                              # bad date
    ])

    check = _import(client, pharmacist, data)
    assert check.status_code == 200, check.text
    summary = check.json()["summary"]
    assert (summary["rows"], summary["create"], summary["update"], summary["errors"]) == (6, 1, 1, 4)
    assert summary["ignored_columns"] == ["Colour"]
    rows = {r["row"]: r for r in check.json()["rows"]}
    assert rows[2]["action"] == "update" and rows[2]["current_stock"] == 100 and rows[2]["new_stock"] == 150
    assert rows[4]["errors"] == ["Name is required"]
    assert "Same medicine as row 3" in rows[6]["errors"]
    assert len(client.get("/pharmacy/drugs", headers=pharmacist).json()) == 1  # a check saves nothing

    done = _import(client, pharmacist, data, dry_run="false")
    assert done.status_code == 200, done.text
    assert done.json()["imported"] == {"created": 1, "updated": 1, "skipped": 4}
    drugs = {d["name"]: d for d in client.get("/pharmacy/drugs", headers=pharmacist).json()}
    assert drugs["Paracetamol"]["quantity_in_stock"] == 150 and drugs["Paracetamol"]["reorder_level"] == 20
    assert drugs["Paracetamol"]["expiration_date"] == "2027-06-30" and drugs["Paracetamol"]["location"] == "A1"
    assert drugs["Amoxicillin"]["quantity_in_stock"] == 200 and drugs["Amoxicillin"]["is_available"]

    replace = _import(client, pharmacist, _csv([["Name", "Strength", "Formulation", "Quantity"],
                                               ["Paracetamol", "500mg", "tablet", "30"]]),
                      dry_run="false", mode="replace")
    assert replace.json()["imported"]["updated"] == 1
    drugs = {d["name"]: d for d in client.get("/pharmacy/drugs", headers=pharmacist).json()}
    assert drugs["Paracetamol"]["quantity_in_stock"] == 30


def test_bulk_upload_reads_the_excel_template(client, hospital_a):
    admin = hospital_a.admin
    template = client.get("/pharmacy/drug-import/template", headers=admin)
    assert template.status_code == 200
    wb = load_workbook(io.BytesIO(template.content))
    assert wb.active.cell(1, 1).value == "Name"

    upload = Workbook()
    ws = upload.active
    ws.append(["Name", "Strength", "Formulation", "Quantity", "Expiry date"])
    ws.append(["Metformin", "500mg", "tablet", 300, datetime(2028, 2, 29)])
    ws.append(["=HYPERLINK(\"http://evil\")", "1mg", "tablet", 1, None])
    buf = io.BytesIO()
    upload.save(buf)
    r = client.post("/pharmacy/drug-import", headers={**admin, "Content-Type": "application/octet-stream"},
                    content=buf.getvalue(), params={"dry_run": "false"})
    assert r.status_code == 200, r.text
    # Formulas are never imported: only a cell's value is read, and this one has none.
    assert r.json()["imported"] == {"created": 1, "updated": 0, "skipped": 1}
    drugs = {d["name"]: d for d in client.get("/pharmacy/drugs", headers=admin).json()}
    assert drugs["Metformin"]["expiration_date"] == "2028-02-29"

    csv_template = client.get("/pharmacy/drug-import/template", headers=admin, params={"format": "csv"})
    assert csv_template.content.startswith("\ufeffName,".encode("utf-8"))


def test_bulk_upload_rejects_bad_files_and_other_roles(client, hospital_a, hospital_b):
    pharmacist = hospital_a.staff_headers("PHARMACIST")
    no_name = _import(client, pharmacist, _csv([["Strength", "Quantity"], ["5mg", "1"]]))
    assert no_name.status_code == 400 and "Name" in no_name.json()["detail"]
    assert _import(client, pharmacist, b"").status_code == 400
    assert _import(client, pharmacist, _csv([["Name"], ["X"]]), dry_run="false").status_code == 200

    triage = hospital_a.staff_headers("TRIAGE")
    assert _import(client, triage, _csv([["Name"], ["Y"]])).status_code == 403
    assert client.get("/pharmacy/drug-import/template", headers=triage).status_code == 403

    # Matching only ever looks at the uploader's own hospital.
    other = _import(client, hospital_b.admin, _csv([["Name"], ["X"]]))
    assert other.json()["summary"]["create"] == 1
