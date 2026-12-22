"""
Hospital data export: an Excel workbook (one formatted sheet per dataset) or CSV.

Each dataset lists its columns explicitly, so secrets (password hashes, badge and
refresh-token hashes) can never leak into an export by a new column being added.
"""
import csv
import io
import json
import zipfile
from datetime import datetime
from typing import Callable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from app.models.appointment import Appointment
from app.models.assignment import Assignment
from app.models.audit import AuditLog
from app.models.care_activity import CareActivity
from app.models.consultation import Consultation
from app.models.department import Department
from app.models.drug import Drug
from app.models.feedback import Feedback
from app.models.lab import LabRequest, LabResult
from app.models.patient import Patient
from app.models.prescription import Prescription
from app.models.supply import Supply
from app.models.triage import Triage
from app.models.user import User


def _v(value):
    """Cell value: enums as their value, everything else as is."""
    return getattr(value, "value", value)


def _vitals(raw):
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in data.items() if v not in (None, ""))
    except (ValueError, TypeError):
        pass
    return raw


def _assessment(raw, key):
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data.get(key)
    except (ValueError, TypeError):
        pass
    return raw if key == "triage_notes" else None


Column = tuple[str, Callable]

# dataset key -> (sheet title, model, order column, columns)
DATASETS: dict[str, tuple[str, type, object, list[Column]]] = {
    "patients": ("Patients", Patient, Patient.created_at, [
        ("Patient ID", lambda r: r.patient_id), ("First name", lambda r: r.first_name),
        ("Last name", lambda r: r.last_name), ("Gender", lambda r: r.gender),
        ("Date of birth", lambda r: r.date_of_birth), ("Phone", lambda r: r.phone),
        ("Address", lambda r: r.address), ("Allergies", lambda r: r.allergies),
        ("Workflow status", lambda r: r.workflow_status), ("Department ID", lambda r: r.department_id),
        ("Notes", lambda r: r.notes), ("Registered", lambda r: r.created_at),
    ]),
    "triage": ("Triage", Triage, Triage.created_at, [
        ("Triage ID", lambda r: r.triage_id), ("Patient ID", lambda r: r.patient_id),
        ("Officer", lambda r: r.nurse_name), ("Priority", lambda r: r.priority),
        ("Complaints", lambda r: _assessment(r.assessment_notes, "complaints")),
        ("Vital signs", lambda r: _vitals(r.vital_signs)),
        ("Notes", lambda r: _assessment(r.assessment_notes, "triage_notes")), ("Date", lambda r: r.created_at),
    ]),
    "appointments": ("Appointments", Appointment, Appointment.scheduled_date, [
        ("Appointment ID", lambda r: r.appointment_id), ("Patient ID", lambda r: r.patient_id),
        ("Patient", lambda r: r.patient_name), ("Doctor", lambda r: r.doctor_name),
        ("Type", lambda r: _v(r.appointment_type)), ("Status", lambda r: _v(r.status)),
        ("Scheduled (UTC)", lambda r: r.scheduled_date), ("Duration (min)", lambda r: r.duration_minutes),
        ("Reason", lambda r: r.reason), ("Cancellation reason", lambda r: r.cancellation_reason),
        ("Created", lambda r: r.created_at),
    ]),
    "consultations": ("Consultations", Consultation, Consultation.consultation_date, [
        ("Patient ID", lambda r: r.patient_id), ("Doctor", lambda r: r.doctor_name),
        ("Type", lambda r: _v(r.consultation_type)), ("Chief complaint", lambda r: r.chief_complaint),
        ("Assessment", lambda r: r.assessment), ("Diagnosis", lambda r: r.diagnosis),
        ("Treatment plan", lambda r: r.treatment_plan), ("Care notes", lambda r: r.care_notes),
        ("Date", lambda r: r.consultation_date),
    ]),
    "lab_requests": ("Lab Requests", LabRequest, LabRequest.requested_date, [
        ("Request ID", lambda r: r.request_id), ("Patient ID", lambda r: r.patient_id),
        ("Test", lambda r: r.test_type), ("Code", lambda r: r.test_code),
        ("Priority", lambda r: _v(r.priority)), ("Status", lambda r: _v(r.status)),
        ("Doctor", lambda r: r.doctor_name), ("Clinical indication", lambda r: r.clinical_indication),
        ("Requested", lambda r: r.requested_date),
    ]),
    "lab_results": ("Lab Results", LabResult, LabResult.result_date, [
        ("Result ID", lambda r: r.result_id), ("Request ID", lambda r: r.request_id),
        ("Patient ID", lambda r: r.patient_id), ("Test", lambda r: r.test_type),
        ("Result", lambda r: r.result_data), ("Value", lambda r: r.result_numeric),
        ("Unit", lambda r: r.result_unit), ("Reference range", lambda r: r.reference_range),
        ("Flag", lambda r: r.abnormal_flag), ("Interpretation", lambda r: r.interpretation),
        ("Technician", lambda r: r.technician_name), ("Completed", lambda r: r.completed_date),
    ]),
    "prescriptions": ("Prescriptions", Prescription, Prescription.prescribed_date, [
        ("Prescription ID", lambda r: r.prescription_id), ("Patient ID", lambda r: r.patient_id),
        ("Medication", lambda r: r.medication_name), ("Dose", lambda r: r.dose),
        ("Route", lambda r: _v(r.route)), ("Frequency", lambda r: _v(r.frequency)),
        ("Duration", lambda r: r.duration), ("Quantity", lambda r: r.total_quantity),
        ("Doctor", lambda r: r.doctor_name), ("Status", lambda r: _v(r.status)),
        ("Prescribed", lambda r: r.prescribed_date), ("Dispensed", lambda r: r.dispensed_date),
    ]),
    "assignments": ("Assignments", Assignment, Assignment.assigned_date, [
        ("Assignment ID", lambda r: r.assignment_id), ("Patient ID", lambda r: r.patient_id),
        ("Staff", lambda r: r.staff_name), ("Role", lambda r: _v(r.staff_role)),
        ("Assigned by", lambda r: r.assigning_doctor), ("Status", lambda r: _v(r.status)),
        ("Task", lambda r: r.task_description), ("Care instructions", lambda r: r.care_instructions),
        ("Assigned", lambda r: r.assigned_date), ("Start", lambda r: r.start_date), ("End", lambda r: r.end_date),
    ]),
    "care_activities": ("Care Activities", CareActivity, CareActivity.created_at, [
        ("Activity ID", lambda r: r.care_activity_id), ("Patient ID", lambda r: r.patient_id),
        ("Staff", lambda r: r.staff_name), ("Role", lambda r: r.staff_role),
        ("Type", lambda r: _v(r.activity_type)), ("Description", lambda r: r.description),
        ("Observations", lambda r: r.observations), ("Status", lambda r: _v(r.status)),
        ("Date", lambda r: r.created_at),
    ]),
    "staff": ("Staff", User, User.created_at, [
        ("User ID", lambda r: r.user_id), ("Username", lambda r: r.username),
        ("Full name", lambda r: r.full_name), ("Email", lambda r: r.email), ("Role", lambda r: r.role),
        ("Department ID", lambda r: r.department_id), ("Active", lambda r: "Yes" if r.is_active else "No"),
        ("Created", lambda r: r.created_at),
    ]),
    "departments": ("Departments", Department, Department.created_at, [
        ("Department ID", lambda r: r.department_id), ("Name", lambda r: r.name), ("Code", lambda r: r.code),
        ("Location", lambda r: r.location), ("Phone", lambda r: r.phone),
        ("Head doctor ID", lambda r: r.head_doctor_id), ("Active", lambda r: "Yes" if r.is_active else "No"),
    ]),
    "drugs": ("Drugs", Drug, Drug.name, [
        ("Drug ID", lambda r: r.drug_id), ("Name", lambda r: r.name), ("Generic name", lambda r: r.generic_name),
        ("Strength", lambda r: r.strength), ("Formulation", lambda r: r.formulation),
        ("In stock", lambda r: r.quantity_in_stock), ("Reorder level", lambda r: r.reorder_level),
        ("Batch", lambda r: r.batch_number), ("Expires", lambda r: r.expiration_date),
        ("Supplier", lambda r: r.supplier),
    ]),
    "supplies": ("Supplies", Supply, Supply.name, [
        ("Supply ID", lambda r: r.supply_id), ("Name", lambda r: r.name), ("Unit", lambda r: r.unit),
        ("In stock", lambda r: r.quantity_in_stock), ("Reorder level", lambda r: r.reorder_level),
        ("Expires", lambda r: r.expiration_date), ("Supplier", lambda r: r.supplier),
    ]),
    "feedback": ("Feedback", Feedback, Feedback.created_at, [
        ("Feedback ID", lambda r: r.feedback_id), ("Category", lambda r: r.category),
        ("Subject", lambda r: r.subject), ("Message", lambda r: r.message),
        ("From", lambda r: "Anonymous" if r.is_anonymous else r.submitted_by_name),
        ("Role", lambda r: None if r.is_anonymous else r.submitted_by_role),
        ("Status", lambda r: r.status), ("Response", lambda r: r.admin_response),
        ("Submitted", lambda r: r.created_at),
    ]),
    "audit_logs": ("Audit Logs", AuditLog, AuditLog.created_at, [
        ("Time (UTC)", lambda r: r.created_at), ("Event", lambda r: r.event_type),
        ("User", lambda r: r.username), ("Endpoint", lambda r: r.endpoint), ("Method", lambda r: r.method),
        ("Status", lambda r: r.status_code), ("IP", lambda r: r.ip_address), ("Details", lambda r: r.details),
    ]),
}

AUDIT_LOG_LIMIT = 50_000  # newest rows; the audit log can grow very large


def _rows(db: Session, hospital_id: str, key: str):
    _, model, order, _ = DATASETS[key]
    query = db.query(model).filter(model.hospital_id == hospital_id)
    if key == "audit_logs":
        return query.order_by(order.desc()).limit(AUDIT_LOG_LIMIT).all()
    return query.order_by(order).all()


def build_xlsx(db: Session, hospital_id: str, hospital_name: str, keys: list[str]) -> bytes:
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="0F766E")

    summary["A1"] = f"{hospital_name} - data export"
    summary["A1"].font = Font(bold=True, size=14)
    summary["A2"] = f"Generated {datetime.utcnow():%Y-%m-%d %H:%M} UTC. Contains patient data: handle as confidential."
    summary.append([])
    summary.append(["Sheet", "Rows"])
    for cell in summary[4]:
        cell.font, cell.fill = header_font, header_fill

    for key in keys:
        title, _, _, columns = DATASETS[key]
        records = _rows(db, hospital_id, key)
        ws = wb.create_sheet(title)
        ws.append([h for h, _ in columns])
        for cell in ws[1]:
            cell.font, cell.fill = header_font, header_fill
            cell.alignment = Alignment(vertical="center")
        widths = [len(h) for h, _ in columns]
        for record in records:
            values = [_v(fn(record)) for _, fn in columns]
            ws.append(values)
            for cell in ws[ws.max_row]:
                # Free text such as "=HYPERLINK(...)" must stay text, never become a formula.
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    cell.data_type = "s"
            for i, value in enumerate(values):
                if value is not None:
                    widths[i] = max(widths[i], min(len(str(value)), 60))
        for i, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = width + 2
            if columns[i - 1][0].lower().startswith(("registered", "date", "scheduled", "created", "requested",
                                                     "completed", "prescribed", "dispensed", "assigned", "start",
                                                     "end", "submitted", "time")):
                for cell in ws.iter_cols(min_col=i, max_col=i, min_row=2):
                    for c in cell:
                        c.number_format = "yyyy-mm-dd hh:mm"
        ws.freeze_panes = "A2"
        if records:
            ws.auto_filter.ref = ws.dimensions
        summary.append([title, len(records)])

    summary.column_dimensions["A"].width = 24
    summary.column_dimensions["B"].width = 10
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _csv_text(db: Session, hospital_id: str, key: str) -> str:
    _, _, _, columns = DATASETS[key]
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([h for h, _ in columns])
    for record in _rows(db, hospital_id, key):
        row = []
        for _, fn in columns:
            value = _v(fn(record))
            if isinstance(value, datetime):
                value = value.strftime("%Y-%m-%d %H:%M:%S")
            # Neutralise spreadsheet formulas in free text (CSV injection).
            if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
                value = "'" + value
            row.append(value)
        writer.writerow(row)
    # BOM so Excel opens UTF-8 names correctly.
    return "\ufeff" + out.getvalue()


def build_csv(db: Session, hospital_id: str, key: str) -> bytes:
    return _csv_text(db, hospital_id, key).encode("utf-8")


def build_csv_zip(db: Session, hospital_id: str, keys: list[str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for key in keys:
            zf.writestr(f"{key}.csv", _csv_text(db, hospital_id, key))
    return buffer.getvalue()
