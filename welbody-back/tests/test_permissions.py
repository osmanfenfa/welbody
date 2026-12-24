"""Clinical actions belong to clinical roles; permissions are enforced on the server."""
import pytest

from app.core.security import ROLE_PERMISSIONS


@pytest.fixture
def ward(client, hospital_a):
    """A hospital with one patient, a doctor and a pharmacist."""
    triage = hospital_a.staff_headers("TRIAGE")
    return {
        "patient_id": hospital_a.register_patient(triage),
        "triage": triage,
        "doctor": hospital_a.staff_headers("DOCTOR"),
        "pharmacist": hospital_a.staff_headers("PHARMACIST"),
        "admin": hospital_a.admin,
    }


def _prescribe(client, ward, headers, qty="2"):
    return client.post(f"/doctor/patients/{ward['patient_id']}/prescriptions", headers=headers, json={
        "medication_name": "Amoxicillin", "dose": "500mg", "total_quantity": qty,
    })


def test_admin_has_no_clinical_access(client, ward):
    pid, admin = ward["patient_id"], ward["admin"]
    assert client.post(f"/doctor/patients/{pid}/consultations", headers=admin, json={"diagnosis": "x"}).status_code == 403
    assert _prescribe(client, ward, admin).status_code == 403
    assert client.get(f"/doctor/patients/{pid}", headers=admin).status_code == 403
    assert client.get(f"/doctor/patients/{pid}/lab-results", headers=admin).status_code == 403
    assert client.post("/triage/patients/register", headers=admin, json={"first_name": "X"}).status_code == 403
    assert client.get("/nursing/my-assignments", headers=admin).status_code == 403
    assert client.get("/lab-technician/requests/pending", headers=admin).status_code == 403
    assert client.post("/pharmacy/prescriptions/PRX-1/dispense", headers=admin).status_code == 403


def test_admin_keeps_administrative_access(client, ward):
    admin = ward["admin"]
    assert client.get("/admin/users", headers=admin).status_code == 200
    assert client.get("/inventory/drugs", headers=admin).status_code == 200
    assert client.get("/appointments", headers=admin).status_code == 200
    assert client.get("/departments", headers=admin).status_code == 200


def test_doctor_workflow_and_limits(client, ward):
    pid, doctor = ward["patient_id"], ward["doctor"]
    assert client.get("/triage/patients", headers=doctor).status_code == 200  # doctor's patient list page
    assert client.post(f"/doctor/patients/{pid}/consultations", headers=doctor, json={"diagnosis": "malaria"}).status_code == 201
    assert _prescribe(client, ward, doctor).status_code == 201
    assert client.post("/pharmacy/prescriptions/PRX-1/dispense", headers=doctor).status_code == 403
    assert client.get("/admin/users", headers=doctor).status_code == 403


def test_pharmacist_dispenses_but_cannot_prescribe(client, ward):
    assert _prescribe(client, ward, ward["pharmacist"]).status_code == 403


def test_dispense_updates_stock_once_and_blocks_overselling(client, ward):
    pharm = ward["pharmacist"]
    client.post("/pharmacy/drugs", headers=pharm, json={"name": "Amoxicillin", "quantity_in_stock": 3})
    prx = _prescribe(client, ward, ward["doctor"], qty="2").json()["prescription_id"]

    r = client.post(f"/pharmacy/prescriptions/{prx}/dispense", headers=pharm)
    assert r.status_code == 200 and r.json()["remaining"] == 1
    # The same prescription cannot be dispensed twice.
    assert client.post(f"/pharmacy/prescriptions/{prx}/dispense", headers=pharm).status_code == 409

    prx2 = _prescribe(client, ward, ward["doctor"], qty="2").json()["prescription_id"]
    r = client.post(f"/pharmacy/prescriptions/{prx2}/dispense", headers=pharm)
    assert r.status_code == 409 and "available: 1" in r.json()["detail"]


def test_stock_cannot_go_negative(client, ward):
    pharm = ward["pharmacist"]
    drug_id = client.post("/pharmacy/drugs", headers=pharm, json={"name": "Zinc", "quantity_in_stock": 2}).json()["drug_id"]
    r = client.put(f"/pharmacy/drugs/{drug_id}/stock", headers=pharm, json={"quantity": 5, "operation": "decrement"})
    assert r.status_code == 409
    r = client.put(f"/pharmacy/drugs/{drug_id}/stock", headers=pharm, json={"quantity": -1, "operation": "set"})
    assert r.status_code == 422


def test_nurse_sees_only_assigned_patients(client, hospital_a, ward):
    nurse = hospital_a.add_staff("NURSE")
    nurse_headers = hospital_a.login(nurse["username"])
    pid = ward["patient_id"]
    assert client.get(f"/nursing/assigned-patients/{pid}", headers=nurse_headers).status_code == 403

    r = client.post(f"/doctor/patients/{pid}/assignments", headers=ward["doctor"], json={
        "staff_name": nurse["username"], "staff_role": "nurse", "staff_id": nurse["user_id"],
    })
    assert r.status_code == 201, r.text
    assert client.get(f"/nursing/assigned-patients/{pid}", headers=nurse_headers).status_code == 200


def test_access_to_patient_data_is_audited(client, ward):
    client.get(f"/doctor/patients/{ward['patient_id']}", headers=ward["doctor"])
    logs = client.get("/admin/audit-logs", headers=ward["admin"], params={"event_type": "PHI_ACCESS"}).json()["logs"]
    assert any(log["endpoint"] == f"/doctor/patients/{ward['patient_id']}" and log["status_code"] == 200 for log in logs)


def test_every_role_permission_is_used_by_some_endpoint(app):
    """The permission map should describe exactly what the server enforces."""
    import inspect

    from tests.conftest import all_routes
    used = set()
    for route in all_routes(app):
        for dep in getattr(getattr(route, "dependant", None), "dependencies", []) or []:
            stack = [dep]
            while stack:
                d = stack.pop()
                closure = inspect.getclosurevars(d.call).nonlocals if d.call and hasattr(d.call, "__code__") else {}
                used.update(closure.get("permissions", ()))
                stack.extend(d.dependencies)
    declared = {p for perms in ROLE_PERMISSIONS.values() for p in perms}
    assert declared - used == set(), f"declared but never enforced: {declared - used}"
    assert used - declared == set(), f"enforced but granted to no role: {used - declared}"


def test_attending_doctor_works_as_a_doctor_but_does_not_assign(client, hospital_a, ward):
    pid = ward["patient_id"]
    attending = hospital_a.staff_headers("ATTENDING_DOCTOR")
    nurse = hospital_a.add_staff("NURSE")
    # Clinical work, as the doctor does it.
    assert client.get("/triage/patients", headers=attending).status_code == 200
    assert client.get(f"/doctor/patients/{pid}", headers=attending).status_code == 200
    assert client.post(f"/doctor/patients/{pid}/consultations", headers=attending,
                       json={"diagnosis": "malaria"}).status_code == 201
    assert _prescribe(client, ward, attending).status_code == 201
    assert client.get("/doctor/lab-results", headers=attending).status_code == 200
    assert client.get("/wards/board", headers=attending).status_code == 200
    # Reminders for themselves only.
    assert client.post("/tasks", headers=attending, json={"title": "Reassess", "due_in_minutes": 30}).status_code == 201
    r = client.post("/tasks", headers=attending, json={"title": "Check BP", "assignee_id": nurse["user_id"]})
    assert r.status_code == 403 and r.json()["detail"] == "You can set tasks for yourself only"
    assert client.get("/tasks/assignees", headers=attending).status_code == 403
    # No handing out of work.
    assert client.post(f"/doctor/patients/{pid}/assignments", headers=attending, json={
        "staff_id": nurse["user_id"], "staff_role": "NURSE", "task_description": "Observe"}).status_code == 403
    assert client.get("/workload", headers=attending).status_code == 403
    # The doctor keeps all of it.
    doctor = ward["doctor"]
    assert client.get("/tasks/assignees", headers=doctor).status_code == 200
    assert client.post("/tasks", headers=doctor, json={"title": "Check BP", "assignee_id": nurse["user_id"]}).status_code == 201
    assert client.get("/workload", headers=doctor).status_code == 200
