"""The lab technician's queue: pending -> in progress -> completed."""
import pytest


@pytest.fixture
def lab(client, hospital_a):
    triage = hospital_a.staff_headers("TRIAGE")
    doctor = hospital_a.login(hospital_a.add_staff("DOCTOR", "Dr Sesay")["username"])
    tech = hospital_a.staff_headers("LAB_TECHNICIAN")
    return {"patient_id": hospital_a.register_patient(triage), "doctor": doctor, "tech": tech}


def test_completed_tests_show_in_completed(client, lab):
    catalog = client.get("/lab-catalog", headers=lab["doctor"]).json()["tests"]
    ids = {t["code"]: t["id"] for t in catalog}
    made = client.post(f"/doctor/patients/{lab['patient_id']}/lab-requests/batch", headers=lab["doctor"],
                       json={"test_type_ids": [ids["CBC"], ids["MPRDT"]]})
    assert made.status_code == 201, made.text
    first = made.json()[0]["request_id"]

    pending = client.get("/lab-technician/requests/pending", headers=lab["tech"])
    assert pending.status_code == 200, pending.text
    assert len(pending.json()["requests"]) == 2
    assert client.put(f"/lab-technician/requests/{first}/start", headers=lab["tech"]).status_code == 200
    # The form sends blank strings for empty fields.
    body = {"request_id": first, "result_data": "Hb 12.1", "result_numeric": "", "result_unit": "",
            "reference_range": "", "interpretation": "", "abnormal_flag": "Normal", "technician_name": ""}
    r = client.post("/lab-technician/results", headers=lab["tech"], json=body)
    assert r.status_code == 201, r.text

    done = client.get("/lab-technician/completed", headers=lab["tech"])
    assert done.status_code == 200, done.text
    rows = done.json()["requests"]
    assert [x["request_id"] for x in rows] == [first]
    assert rows[0]["result"]["abnormal_flag"] == "Normal"
    assert rows[0]["result"]["result_data"] == "Hb 12.1"
    assert len(client.get("/lab-technician/requests/in-progress", headers=lab["tech"]).json()["requests"]) == 0
    assert len(client.get("/lab-technician/requests/pending", headers=lab["tech"]).json()["requests"]) == 1
    # A result can only be submitted once.
    assert client.post("/lab-technician/results", headers=lab["tech"], json=body).status_code == 409
