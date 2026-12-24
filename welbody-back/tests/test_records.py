"""The full patient record: quick (emergency-first) registration, the SATS suggestion,
record sections, visits and their status, documents, and the admin's non-clinical view."""
import io

import pytest
from PIL import Image

from app.services import triage_scoring


def _db():
    from app.db.session import SessionLocal
    db = SessionLocal()
    db.info["rls_bypass"] = True
    return db


@pytest.fixture
def ward(client, hospital_a):
    return {
        "triage": hospital_a.staff_headers("TRIAGE"),
        "doctor": hospital_a.staff_headers("DOCTOR"),
        "attending": hospital_a.staff_headers("ATTENDING_DOCTOR"),
        "pharmacist": hospital_a.staff_headers("PHARMACIST"),
        "admin": hospital_a.admin,
    }


def _quick(client, headers, **extra):
    body = {"first_name": "Aminata", "last_name": "Kamara", "sex": "Female", "age": 34, "complaints": "Fever"}
    body.update(extra)
    r = client.post("/triage/patients/register", headers=headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _record(client, headers, pid):
    r = client.get(f"/records/patients/{pid}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


# ── SATS suggestion ─────────────────────────────────────────────────────────
def test_tews_matches_the_sats_adult_chart():
    # RR 32 (3) + HR 135 (3) + SBP 75 (2) + temp 39 (2) + responds to voice (1) = 11
    score, _ = triage_scoring.tews({"respiratory_rate": 32, "pulse": 135, "systolic": 75, "temperature": 39,
                                    "consciousness": "Responds to Voice"})
    assert score == 11
    assert triage_scoring.tews({"respiratory_rate": 16, "pulse": 80, "systolic": 120, "temperature": 37,
                                "consciousness": "Alert", "mobility": "Walking"})[0] == 1
    assert triage_scoring.tews({})[0] is None
    assert triage_scoring.suggest({"respiratory_rate": 22, "pulse": 115})["category"] == "Urgent"       # 2+2


def test_tews_bands_and_discriminators():
    s = triage_scoring.suggest
    assert s({"pulse": 80})["category"] == "Non-Urgent"
    assert s({"pulse": 115, "respiratory_rate": 22})["category"] == "Urgent"                 # 4
    assert s({"pulse": 115, "respiratory_rate": 22, "mobility": "Walks with help"})["category"] == "Very Urgent"  # 5
    assert s({"pulse": 135, "respiratory_rate": 32, "systolic": 120, "trauma": "Yes"})["category"] == "Emergency"  # 7
    # A danger sign raises the category; it never lowers it.
    assert s({"pulse": 80}, {"signs_of_shock": "Yes"})["category"] == "Emergency"
    assert s({"pulse": 80}, {"chest_pain": "Yes"})["colour"] == "Orange"
    assert s({"spo2": 88})["category"] == "Very Urgent"
    assert s(pregnancy={"status": "Pregnant", "labour_status": "Delivery Imminent"})["category"] == "Emergency"
    # Children: no adult TEWS; emergency signs still count.
    child = s({"pulse": 160, "respiratory_rate": 50}, age_years=3)
    assert child["tews"] is None and child["category"] is None
    assert s(paediatric={"danger_signs": ["Convulsions"]}, age_years=2)["category"] == "Emergency"
    assert s(paediatric={"dehydration": "Severe Dehydration"}, age_years=2)["category"] == "Emergency"


# ── Quick registration ──────────────────────────────────────────────────────
def test_unidentified_emergency_patient_is_registered_in_seconds(client, ward):
    r = client.post("/triage/patients/register", headers=ward["triage"], json={
        "identification_status": "Unidentified", "sex": "Male", "age": 30, "arrival_type": "Ambulance",
        "danger_signs": {"signs_of_shock": "Yes", "severe_bleeding": "Yes"},
        "vitals": {"pulse": 135, "systolic": 70, "respiratory_rate": 30, "consciousness": "Responds to Pain"},
        "category": "Emergency",
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["first_name"] == "Unidentified" and body["identification_status"] == "Unidentified"
    assert body["suggestion"]["category"] == "Emergency" and body["suggestion"]["tews"] >= 7
    t = body["latest_triage"]
    assert t["category"] == "Emergency" and t["colour"] == "Red" and t["acuity"] == 1
    assert t["status"] == "Awaiting Consultation" and t["encounter_number"].startswith("ENC-")
    assert t["vital_signs"]["heart_rate"] == 135  # older screens read this
    rec = _record(client, ward["triage"], body["patient_id"])
    sections = rec["encounters"][0]["sections"]
    assert sections["visit"]["data"]["arrival_type"] == "Ambulance"
    assert sections["danger_signs"]["data"]["signs_of_shock"] == "Yes"
    assert sections["classification"]["data"]["category"] == "Emergency"


def test_registration_needs_a_name_unless_unidentified(client, ward):
    r = client.post("/triage/patients/register", headers=ward["triage"], json={"complaints": "pain"})
    assert r.status_code == 422
    r = client.post("/triage/patients/register", headers=ward["triage"],
                    json={"first_name": "A", "danger_signs": {"chest_pain": "Maybe"}})
    assert r.status_code == 422 and "chest_pain" in r.json()["detail"]["fields"]


def test_registration_errors_name_the_field_and_the_problem(client, ward):
    """A refused registration says exactly which answer is wrong, not just "correct it"."""
    url, h = "/triage/patients/register", ward["triage"]
    r = client.post(url, headers=h, json={"first_name": "A", "vitals": {"temperature": 98.6}})
    assert r.status_code == 422
    d = r.json()["detail"]
    assert d["fields"]["temperature"] == "98.6 looks like °F; enter it in °C (normal is about 37)"
    assert d["message"] == ("Check these answers in vital signs: "
                            "Temperature: 98.6 looks like °F; enter it in °C (normal is about 37).")

    r = client.post(url, headers=h, json={"first_name": "A", "vitals": {"pulse": 88.5, "spo2": 101}})
    d = r.json()["detail"]
    assert d["fields"] == {"pulse": "Enter a whole number", "spo2": "Must be at most 100 %"}
    assert "Pulse: enter a whole number" in d["message"]
    assert "Oxygen saturation (SpO₂): must be at most 100 %" in d["message"]

    r = client.post(url, headers=h, json={"first_name": "A", "vitals": {"systolic": 80, "diastolic": 120}})
    assert r.json()["detail"]["fields"] == {"diastolic": "Must be lower than the systolic pressure"}

    r = client.post(url, headers=h, json={"first_name": "A", "age": 200})
    assert r.json()["detail"]["message"] == "Check these answers in identification: Age: must be at most 130."

    r = client.post(url, headers=h, json={"complaints": "pain"})
    assert "first name" in r.json()["detail"]

    # Nothing was registered by the refused attempts; a correct one goes through.
    ok = client.post(url, headers=h, json={"first_name": "A", "vitals": {"temperature": 37.0, "systolic": 120, "diastolic": 80}})
    assert ok.status_code == 201, ok.text


def test_old_style_registration_still_works(client, ward):
    body = _quick(client, ward["triage"], priority="urgent", vital_signs={"blood_pressure": "120/80"})
    t = body["latest_triage"]
    assert t["category"] == "Urgent" and t["priority"] == "urgent" and t["vital_signs"]["blood_pressure"] == "120/80"


# ── Sections ────────────────────────────────────────────────────────────────
def test_sections_are_validated_against_their_definition(client, ward):
    pid = _quick(client, ward["triage"])["patient_id"]
    url = f"/records/patients/{pid}/sections/identification"
    bad = client.put(url, headers=ward["triage"], json={"first_name": "Aminata", "marital_status": "Complicated"})
    assert bad.status_code == 422 and "marital_status" in bad.json()["detail"]["fields"]
    assert client.put(url, headers=ward["triage"], json={"first_name": "A", "shoe_size": 9}).status_code == 422
    ok = client.put(url, headers=ward["triage"], json={
        "first_name": "Aminata", "middle_name": "F.", "last_name": "Kamara", "sex": "Female",
        "district": "Bo", "chiefdom": "Kakua", "hospital_number": "BO-1234", "marital_status": "Married"})
    assert ok.status_code == 200, ok.text
    rec = _record(client, ward["triage"], pid)
    assert rec["patient"]["name"] == "Aminata F. Kamara" and rec["patient"]["hospital_number"] == "BO-1234"
    assert rec["sections"]["identification"]["data"]["chiefdom"] == "Kakua"
    # Hospital numbers are searchable.
    found = client.get("/triage/patients", headers=ward["triage"], params={"q": "BO-1234"}).json()
    assert [p["patient_id"] for p in found["patients"]] == [pid]


def test_vitals_keep_the_older_views_in_step(client, ward):
    body = _quick(client, ward["triage"])
    pid, enc = body["patient_id"], body["latest_triage"]["triage_id"]
    r = client.put(f"/records/patients/{pid}/sections/vitals", headers=ward["triage"], params={"encounter_id": enc},
                   json={"systolic": 128, "diastolic": 84, "pulse": 92, "temperature": 38.9, "weight": 70, "height": 175})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["bmi"] == 22.9
    doctor_view = client.get(f"/doctor/patients/{pid}", headers=ward["doctor"]).json()["latest_triage"]
    assert doctor_view["vital_signs"]["blood_pressure"] == "128/84" and doctor_view["vital_signs"]["heart_rate"] == 92
    # A visit section needs its visit.
    assert client.put(f"/records/patients/{pid}/sections/vitals", headers=ward["triage"],
                      json={"pulse": 80}).status_code == 400


def test_allergy_list_updates_the_patient_allergies(client, ward):
    pid = _quick(client, ward["triage"])["patient_id"]
    url = f"/records/patients/{pid}/sections/allergies/items"
    a = client.post(url, headers=ward["doctor"], json={"allergen": "Penicillin", "severity": "Severe", "status": "Active"})
    assert a.status_code == 201, a.text
    client.post(url, headers=ward["triage"], json={"allergen": "Peanuts", "type": "Food"})
    patient = client.get(f"/triage/patients/{pid}", headers=ward["triage"]).json()
    assert patient["allergies"] == "Penicillin (Severe); Peanuts"
    assert client.delete(f"{url}/{a.json()['id']}", headers=ward["doctor"]).status_code == 204
    assert client.get(f"/triage/patients/{pid}", headers=ward["triage"]).json()["allergies"] == "Peanuts"


def test_visit_status_follows_the_patient(client, ward):
    body = _quick(client, ward["triage"])
    pid, enc = body["patient_id"], body["latest_triage"]["triage_id"]
    assert body["latest_triage"]["status"] == "Triage in Progress"
    q = {"encounter_id": enc}
    client.put(f"/records/patients/{pid}/sections/classification", headers=ward["triage"], params=q,
               json={"scale": "SATS", "category": "Very Urgent"})
    assert _record(client, ward["triage"], pid)["encounters"][0]["status"] == "Awaiting Consultation"
    client.post(f"/doctor/patients/{pid}/consultations", headers=ward["doctor"], json={"diagnosis": "Malaria"})
    assert _record(client, ward["triage"], pid)["encounters"][0]["status"] == "Under Consultation"
    # A reassessment can change the category.
    client.post(f"/records/patients/{pid}/sections/reassessments/items", headers=ward["doctor"], params=q,
                json={"reason": "Deteriorating Condition", "new_category": "Emergency"})
    enc0 = _record(client, ward["triage"], pid)["encounters"][0]
    assert enc0["category"] == "Emergency" and enc0["colour"] == "Red"
    item = enc0["sections"]["reassessments"]["data"][0]
    assert item["previous_category"] == "Very Urgent" and item["category_changed"] == "Yes"
    client.put(f"/records/patients/{pid}/sections/disposition", headers=ward["doctor"], params=q,
               json={"disposition": "Admission", "destination_department": "Medical ward"})
    assert _record(client, ward["triage"], pid)["encounters"][0]["status"] == "Admitted"

    # A returning patient: a new visit waits for triage, and shows first.
    new = client.post(f"/records/patients/{pid}/visits", headers=ward["triage"], json={"visit_type": "Follow-up"})
    assert new.status_code == 201 and new.json()["status"] == "Awaiting Triage"
    rec = _record(client, ward["triage"], pid)
    assert len(rec["encounters"]) == 2 and rec["encounters"][0]["status"] == "Awaiting Triage"


def test_queue_lists_open_visits_most_urgent_first(client, ward):
    green = _quick(client, ward["triage"], first_name="Green", category="Non-Urgent")["patient_id"]
    red = _quick(client, ward["triage"], first_name="Red", category="Emergency")["patient_id"]
    done = _quick(client, ward["triage"], first_name="Done", category="Urgent")
    client.put(f"/records/patients/{done['patient_id']}/sections/disposition", headers=ward["triage"],
               params={"encounter_id": done["latest_triage"]["triage_id"]}, json={"disposition": "Discharged"})
    listed = client.get("/triage/patients", headers=ward["triage"], params={"visit_status": "open"}).json()
    assert [p["patient_id"] for p in listed["patients"]] == [red, green]


# ── Who may do what ─────────────────────────────────────────────────────────
def test_section_permissions(client, ward):
    body = _quick(client, ward["triage"])
    pid, enc = body["patient_id"], body["latest_triage"]["triage_id"]
    q = {"encounter_id": enc}
    # Doctors record history and follow-up, not triage classification or identity.
    assert client.put(f"/records/patients/{pid}/sections/medical_history", headers=ward["doctor"],
                      json={"has_history": "Yes", "conditions": ["Hypertension"]}).status_code == 200
    assert client.put(f"/records/patients/{pid}/sections/classification", headers=ward["doctor"], params=q,
                      json={"category": "Urgent"}).status_code == 403
    assert client.put(f"/records/patients/{pid}/sections/identification", headers=ward["doctor"],
                      json={"first_name": "X"}).status_code == 403
    # Attending doctors work as doctors: they keep the care sections up to date, but like
    # the doctor they do not change the registration or triage sections.
    assert client.get(f"/records/patients/{pid}", headers=ward["attending"]).status_code == 200
    assert client.post(f"/records/patients/{pid}/sections/allergies/items", headers=ward["attending"],
                       json={"allergen": "x"}).status_code == 201
    assert client.put(f"/records/patients/{pid}/sections/identification", headers=ward["attending"],
                      json={"first_name": "X"}).status_code == 403
    # Pharmacists have no access to the record.
    assert client.get(f"/records/patients/{pid}", headers=ward["pharmacist"]).status_code == 403


def test_admin_sees_identity_payment_and_staff_but_no_clinical_detail(client, ward):
    body = _quick(client, ward["triage"], category="Urgent")
    pid, enc = body["patient_id"], body["latest_triage"]["triage_id"]
    client.put(f"/records/patients/{pid}/sections/vitals", headers=ward["triage"], params={"encounter_id": enc},
               json={"pulse": 99})
    client.post(f"/records/patients/{pid}/sections/allergies/items", headers=ward["triage"], json={"allergen": "Sulfa"})
    admin = ward["admin"]

    rec = _record(client, admin, pid)
    assert set(rec["sections"]) <= {"identification", "next_of_kin", "administrative"}
    assert all("sections" not in e for e in rec["encounters"])
    # Admin keeps payment and contacts up to date, nothing clinical.
    assert client.put(f"/records/patients/{pid}/sections/administrative", headers=admin,
                      json={"insurance_status": "Insured", "insurance_provider": "NHIS", "registration_fee": "Paid"}
                      ).status_code == 200
    assert client.put(f"/records/patients/{pid}/sections/vitals", headers=admin, params={"encounter_id": enc},
                      json={"pulse": 60}).status_code == 403
    assert client.post(f"/records/patients/{pid}/sections/allergies/items", headers=admin,
                       json={"allergen": "x"}).status_code == 403
    assert client.get(f"/records/patients/{pid}/documents", headers=admin).status_code == 403

    # The staff who worked on the patient, including who dispensed.
    client.post("/pharmacy/drugs", headers=ward["pharmacist"], json={"name": "Amoxicillin", "quantity_in_stock": 30})
    rx = client.post(f"/doctor/patients/{pid}/prescriptions", headers=ward["doctor"],
                     json={"medication_name": "Amoxicillin", "dose": "500mg", "total_quantity": "21"}).json()
    assert client.post(f"/pharmacy/prescriptions/{rx['prescription_id']}/dispense",
                       headers=ward["pharmacist"]).status_code == 200
    page = client.get(f"/admin/patients/{pid}", headers=admin)
    assert page.status_code == 200, page.text
    page = page.json()
    roles = {p["role"] for p in page["staff"]}
    assert {"Triage", "Doctor", "Pharmacist"} <= roles
    actions = {a["action"] for p in page["staff"] for a in p["actions"]}
    assert {"Registered the patient", "Prescribed medication", "Dispensed medication"} <= actions
    assert "category" not in page["encounters"][0]
    listed = client.get("/admin/patients", headers=admin, params={"q": "Aminata"}).json()
    assert pid in [p["patient_id"] for p in listed["patients"]]
    # Clinical staff do not use the admin pages.
    assert client.get(f"/admin/patients/{pid}", headers=ward["doctor"]).status_code == 403


def test_other_hospitals_cannot_read_the_record(client, ward, hospital_b):
    pid = _quick(client, ward["triage"])["patient_id"]
    other = hospital_b.staff_headers("TRIAGE")
    assert client.get(f"/records/patients/{pid}", headers=other).status_code == 404
    assert client.put(f"/records/patients/{pid}/sections/next_of_kin", headers=other,
                      json={"kin_name": "x"}).status_code == 404
    assert client.get(f"/admin/patients/{pid}", headers=hospital_b.admin).status_code == 404


# ── Documents ───────────────────────────────────────────────────────────────
def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 50), (200, 30, 30)).save(out, format="PNG")
    return out.getvalue()


def test_documents_upload_download_and_photo(client, ward):
    pid = _quick(client, ward["triage"])["patient_id"]
    pdf = b"%PDF-1.4\n%fake but starts like a PDF\n"
    up = client.post(f"/records/patients/{pid}/documents", headers={**ward["triage"], "Content-Type": "application/pdf"},
                     params={"document_type": "Referral Letter", "filename": "../../etc/letter.pdf"}, content=pdf)
    assert up.status_code == 201, up.text
    doc = up.json()
    assert doc["filename"] == "letter.pdf"
    listed = client.get(f"/records/patients/{pid}/documents", headers=ward["doctor"]).json()["documents"]
    assert [d["document_id"] for d in listed] == [doc["document_id"]]
    got = client.get(f"/records/documents/{doc['document_id']}", headers=ward["doctor"])
    assert got.status_code == 200 and got.content == pdf and got.headers["content-type"] == "application/pdf"

    # Not a PDF or an image: refused, whatever the name says.
    bad = client.post(f"/records/patients/{pid}/documents", headers=ward["triage"],
                      params={"document_type": "Other", "filename": "x.pdf"}, content=b"<script>alert(1)</script>")
    assert bad.status_code == 400
    assert client.post(f"/records/patients/{pid}/documents", headers=ward["triage"],
                       params={"document_type": "Selfie"}, content=pdf).status_code == 422

    photo = client.post(f"/records/patients/{pid}/documents", headers=ward["triage"],
                        params={"document_type": "Patient Photograph", "filename": "p.png"}, content=_png())
    assert photo.status_code == 201, photo.text
    img = client.get(f"/records/patients/{pid}/photo", headers=ward["triage"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"


def test_record_and_documents_are_encrypted_at_rest(client, ward):
    from sqlalchemy import text
    pid = _quick(client, ward["triage"])["patient_id"]
    client.post(f"/records/patients/{pid}/sections/allergies/items", headers=ward["triage"],
                json={"allergen": "Penicillin"})
    client.post(f"/records/patients/{pid}/documents", headers=ward["triage"],
                params={"document_type": "Laboratory Result", "filename": "r.pdf"}, content=b"%PDF-1.4 secret result")
    db = _db()
    try:
        data = db.execute(text("SELECT data FROM clinical_records WHERE patient_id = :p AND section = 'allergies'"),
                          {"p": pid}).scalar()
        content = db.execute(text("SELECT content FROM patient_documents WHERE patient_id = :p"), {"p": pid}).scalar()
    finally:
        db.close()
    assert data.startswith("enc1:") and "Penicillin" not in data
    assert bytes(content).startswith(b"enc1:") and b"secret result" not in bytes(content)


def test_forms_definition_is_served(client, ward):
    r = client.get("/records/forms", headers=ward["pharmacist"])
    assert r.status_code == 200
    keys = {s["key"] for s in r.json()["sections"]}
    assert {"identification", "next_of_kin", "visit", "vitals", "danger_signs", "classification", "pregnancy",
            "paediatric", "investigations", "interventions", "reassessments", "disposition", "referral",
            "medical_history", "medications", "allergies", "administrative"} <= keys
    score = client.post("/records/score", headers=ward["triage"],
                        json={"vitals": {"pulse": 135, "respiratory_rate": 32, "systolic": 70}})
    assert score.status_code == 200 and score.json()["colour"] == "Red"
