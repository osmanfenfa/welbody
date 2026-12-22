"""One hospital must never see or change another hospital's data."""


def test_audit_logs_are_per_hospital(client, hospital_a, hospital_b):
    hospital_a.add_staff("NURSE")
    logs_b = client.get("/admin/audit-logs", headers=hospital_b.admin).json()["logs"]
    assert logs_b, "hospital B should see its own signup event"
    assert all("Hospital A" not in (log["details"] or "") for log in logs_b)
    assert not any(log["event_type"] == "USER_CREATED" for log in logs_b)

    logs_a = client.get("/admin/audit-logs", headers=hospital_a.admin).json()["logs"]
    assert any(log["event_type"] == "USER_CREATED" for log in logs_a)


def test_inventory_drugs_are_per_hospital(client, hospital_a, hospital_b):
    r = client.post("/inventory/drugs", headers=hospital_a.admin, json={"name": "Amoxicillin", "quantity_in_stock": 10})
    assert r.status_code == 201
    drug_id = r.json()["drug_id"]

    assert client.get("/inventory/drugs", headers=hospital_b.admin).json() == []
    assert client.get(f"/inventory/drugs/{drug_id}", headers=hospital_b.admin).status_code == 404
    assert client.put(f"/inventory/drugs/{drug_id}", headers=hospital_b.admin, json={"name": "x"}).status_code == 404
    assert client.put(f"/inventory/drugs/{drug_id}/stock", headers=hospital_b.admin,
                      json={"quantity": 0, "operation": "set"}).status_code == 404
    assert client.delete(f"/inventory/drugs/{drug_id}", headers=hospital_b.admin).status_code == 404

    # Hospital A's stock is untouched.
    assert client.get(f"/inventory/drugs/{drug_id}", headers=hospital_a.admin).json()["quantity_in_stock"] == 10


def test_inventory_supplies_are_per_hospital(client, hospital_a, hospital_b):
    r = client.post("/inventory/supplies", headers=hospital_a.admin, json={"name": "Gloves", "quantity_in_stock": 100})
    assert r.status_code == 201
    supply_id = r.json()["supply_id"]

    assert client.get("/inventory/supplies", headers=hospital_b.admin).json() == []
    assert client.get(f"/inventory/supplies/{supply_id}", headers=hospital_b.admin).status_code == 404
    assert client.put(f"/inventory/supplies/{supply_id}/stock", headers=hospital_b.admin,
                      json={"quantity": 0, "operation": "set"}).status_code == 404


def test_pharmacy_cannot_touch_other_hospitals_drugs(client, hospital_a, hospital_b):
    pharm_a = hospital_a.staff_headers("PHARMACIST")
    pharm_b = hospital_b.staff_headers("PHARMACIST")
    drug_id = client.post("/pharmacy/drugs", headers=pharm_a, json={"name": "Paracetamol", "quantity_in_stock": 5}).json()["drug_id"]

    assert client.put(f"/pharmacy/drugs/{drug_id}/stock", headers=pharm_b, json={"quantity": 0}).status_code == 404
    assert client.put(f"/pharmacy/drugs/{drug_id}/availability", headers=pharm_b, json={"is_available": False}).status_code == 404


def test_patient_records_are_per_hospital(client, hospital_a, hospital_b):
    patient_id = hospital_a.register_patient(hospital_a.staff_headers("TRIAGE"))
    doctor_b = hospital_b.staff_headers("DOCTOR")
    pharm_b = hospital_b.staff_headers("PHARMACIST")

    assert client.get(f"/doctor/patients/{patient_id}", headers=doctor_b).status_code == 404
    assert client.get(f"/triage/patients/{patient_id}", headers=doctor_b).status_code == 404
    assert client.post(f"/doctor/patients/{patient_id}/consultations", headers=doctor_b, json={"diagnosis": "x"}).status_code == 404
    assert client.get(f"/pharmacy/patients/{patient_id}/medications", headers=pharm_b).status_code == 404
    assert client.get(f"/pharmacy/patients/{patient_id}/medication-list", headers=pharm_b).status_code == 404


def test_admin_cannot_manage_users_of_another_hospital(client, hospital_a, hospital_b):
    nurse = hospital_a.add_staff("NURSE")
    assert client.get(f"/admin/users/{nurse['user_id']}", headers=hospital_b.admin).status_code == 404
    assert client.put(f"/admin/users/{nurse['user_id']}", headers=hospital_b.admin, json={"is_active": False}).status_code == 404
    assert client.delete(f"/admin/users/{nurse['user_id']}", headers=hospital_b.admin).status_code == 404


def test_doctor_cannot_assign_staff_from_another_hospital(client, hospital_a, hospital_b):
    patient_id = hospital_a.register_patient(hospital_a.staff_headers("TRIAGE"))
    doctor_a = hospital_a.staff_headers("DOCTOR")
    nurse_b = hospital_b.add_staff("NURSE")
    r = client.post(f"/doctor/patients/{patient_id}/assignments", headers=doctor_a, json={
        "staff_name": nurse_b["username"], "staff_role": "nurse", "staff_id": nurse_b["user_id"],
    })
    assert r.status_code == 400
