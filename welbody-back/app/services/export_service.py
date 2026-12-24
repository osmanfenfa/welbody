"""
Hospital data export, organised for analysis and presentation.

Excel (.xlsx):
- "Summary": what the file is, a linked table of contents and key figures (patients, visits by
  triage category and month, top diagnoses, prescriptions, lab tests, beds) ready for slides.
- One sheet per dataset, each an Excel Table (filter buttons, banded rows, ready for pivot
  tables), with names next to IDs, readable values ("Very Urgent", "Female", "Yes"), real
  date and number cells, frozen header, sensible widths, landscape print set-up.
- "Data dictionary": every column of every sheet and what it means.

CSV: the same columns and labels, dates as YYYY-MM-DD, a README.txt data dictionary in the ZIP.

Each dataset lists its columns explicitly, so secrets (password hashes, badge, MFA and refresh-token
secrets) can never leak into an export because a new column was added to a table.
"""
import csv
import io
import json
import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Callable, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.appointment import Appointment
from app.models.assignment import Assignment
from app.models.audit import AuditLog
from app.models.care_activity import CareActivity
from app.models.consultation import Consultation
from app.models.department import Department
from app.models.drug import Drug
from app.models.feedback import Feedback
from app.models.lab import LabRequest, LabResult
from app.models.operations import Bed, Equipment, FreeCareEnrolment, LeaveRequest, Shift, StaffCredential, Ward
from app.models.patient import Patient
from app.models.prescription import Prescription
from app.models.supply import Supply
from app.models.triage import Triage
from app.models.training import TrainingCourse, TrainingEnrolment
from app.models.user import User

BRAND = "0F766E"
INK = "0F172A"
MUTED = "64748B"

ROLE_LABELS = {
    "ADMIN": "Admin", "DOCTOR": "Doctor", "ATTENDING_DOCTOR": "Attending doctor", "NURSE": "Nurse",
    "SURGEON": "Surgeon", "TRIAGE": "Triage officer", "LAB_TECHNICIAN": "Lab technician", "PHARMACIST": "Pharmacist",
}
SEX_LABELS = {"F": "Female", "FEMALE": "Female", "M": "Male", "MALE": "Male", "O": "Other", "OTHER": "Other"}
TRIAGE_ORDER = ["Emergency", "Very Urgent", "Urgent", "Non-Urgent"]
TRIAGE_COLOUR = {"Emergency": "Red", "Very Urgent": "Orange", "Urgent": "Yellow", "Non-Urgent": "Green"}


# ── value helpers ──────────────────────────────────────────────────────────────
def _v(value):
    """Enums as their value."""
    return getattr(value, "value", value)


def label(value) -> Optional[str]:
    """'in_progress' -> 'In progress', 'DISPENSED' -> 'Dispensed'; keeps already-readable text."""
    value = _v(value)
    if value in (None, ""):
        return None
    text = str(value)
    if text.isupper() or "_" in text or text.islower():
        text = text.replace("_", " ").strip().lower()
        return text[:1].upper() + text[1:]
    return text


def yes_no(value) -> Optional[str]:
    return None if value is None else ("Yes" if value else "No")


def local(dt) -> Optional[datetime]:
    """Stored times are UTC; the export shows hospital local time."""
    if not isinstance(dt, datetime):
        return None
    if dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None) - (dt.utcoffset() or timedelta(0))
    return dt + timedelta(minutes=settings.LOCAL_UTC_OFFSET_MINUTES)


_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d %b %Y", "%d %B %Y")


def as_date(value) -> Optional[date]:
    """A date column from text or datetime; unknown text stays None (the raw text is kept elsewhere)."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return local(value).date()
    if isinstance(value, date):
        return value
    text = str(value).strip()[:10]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def number(value) -> Optional[float]:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return value
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)", str(value))
    return float(m.group(1)) if m else None


def _json(raw) -> dict:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except (TypeError, ValueError):
        return {}


def _vital(raw, *keys):
    data = _json(raw)
    for k in keys:
        if data.get(k) not in (None, ""):
            return number(data[k])
    return None


def age_years(p: Patient) -> Optional[float]:
    born = as_date(p.date_of_birth)
    if born:
        today = date.today()
        return today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    if p.age is None:
        return None
    unit = (p.age_unit or "years").lower()
    if unit.startswith("month"):
        return round(p.age / 12, 1)
    if unit.startswith(("week", "day")):
        return 0
    return p.age


def age_group(years) -> Optional[str]:
    if years is None:
        return None
    for limit, name in ((1, "Under 1"), (5, "1-4"), (15, "5-14"), (25, "15-24"), (50, "25-49"), (65, "50-64")):
        if years < limit:
            return name
    return "65 and over"


# ── dataset definitions ────────────────────────────────────────────────────────
@dataclass
class Col:
    header: str
    get: Callable[[Any, "Context"], Any]
    kind: str = "text"            # text | long | date | datetime | int | number | money
    meaning: str = ""


@dataclass
class Dataset:
    key: str
    title: str
    description: str
    model: type
    order: Any
    columns: list[Col]
    newest_first: bool = False
    limit: Optional[int] = None


@dataclass
class Context:
    """Lookups so sheets show names, not only IDs."""
    patients: dict = field(default_factory=dict)
    staff: dict = field(default_factory=dict)
    departments: dict = field(default_factory=dict)
    wards: dict = field(default_factory=dict)
    courses: dict = field(default_factory=dict)

    def patient_name(self, pid):
        p = self.patients.get(pid)
        return " ".join(x for x in (p.first_name, p.last_name) if x) if p else None

    def hospital_number(self, pid):
        p = self.patients.get(pid)
        return p.hospital_number if p else None


def _pid(meaning="The patient's system ID"):
    return Col("Patient ID", lambda r, c: r.patient_id, meaning=meaning)


def _pname():
    return Col("Patient name", lambda r, c: c.patient_name(r.patient_id), meaning="First and last name")


def _hno():
    return Col("Hospital number", lambda r, c: c.hospital_number(r.patient_id), meaning="The hospital's own patient number")


DATASETS: dict[str, Dataset] = {}


def _add(ds: Dataset) -> None:
    DATASETS[ds.key] = ds


_add(Dataset("patients", "Patients", "Every registered patient, one row each.", Patient, Patient.created_at, [
    Col("Patient ID", lambda r, c: r.patient_id),
    Col("Hospital number", lambda r, c: r.hospital_number),
    Col("First name", lambda r, c: r.first_name), Col("Middle name", lambda r, c: r.middle_name),
    Col("Last name", lambda r, c: r.last_name),
    Col("Sex", lambda r, c: SEX_LABELS.get((r.gender or "").upper(), label(r.gender))),
    Col("Date of birth", lambda r, c: as_date(r.date_of_birth), "date"),
    Col("Age (years)", lambda r, c: age_years(r), "number", "From date of birth, else the age given at registration"),
    Col("Age group", lambda r, c: age_group(age_years(r)), meaning="Standard reporting bands"),
    Col("Phone", lambda r, c: r.phone), Col("Address", lambda r, c: r.address, "long"),
    Col("Allergies", lambda r, c: r.allergies, "long"),
    Col("Patient type", lambda r, c: label(r.patient_type)),
    Col("Identified", lambda r, c: label(r.identification_status), meaning="Known, or unknown (e.g. unconscious)"),
    Col("Current status", lambda r, c: label(r.workflow_status)),
    Col("Department", lambda r, c: c.departments.get(r.department_id)),
    Col("Registered by", lambda r, c: r.registered_by_name),
    Col("Registered on", lambda r, c: local(r.created_at), "datetime"),
]))

_add(Dataset("triage", "Visits and triage", "Each visit (encounter) with its triage category and first vital signs.",
             Triage, Triage.created_at, [
    Col("Visit number", lambda r, c: r.encounter_number), _pid(), _pname(), _hno(),
    Col("Arrived", lambda r, c: local(r.created_at), "datetime"),
    Col("Month", lambda r, c: local(r.created_at).strftime("%Y-%m") if r.created_at else None, meaning="For monthly totals"),
    Col("Arrival", lambda r, c: label(r.arrival_type)),
    Col("Triage category", lambda r, c: r.category, meaning="Emergency, Very Urgent, Urgent or Non-Urgent (SATS)"),
    Col("Triage colour", lambda r, c: TRIAGE_COLOUR.get(r.category), meaning="Red, Orange, Yellow or Green"),
    Col("TEWS score", lambda r, c: r.tews_score, "int", "Triage Early Warning Score"),
    Col("Complaints", lambda r, c: _json(r.assessment_notes).get("complaints") or None, "long"),
    Col("Temperature (°C)", lambda r, c: _vital(r.vital_signs, "temperature"), "number"),
    Col("Systolic BP (mmHg)", lambda r, c: _vital(r.vital_signs, "systolic", "blood_pressure_systolic"), "number"),
    Col("Diastolic BP (mmHg)", lambda r, c: _vital(r.vital_signs, "diastolic", "blood_pressure_diastolic"), "number"),
    Col("Pulse (bpm)", lambda r, c: _vital(r.vital_signs, "pulse", "heart_rate"), "number"),
    Col("Respiratory rate (/min)", lambda r, c: _vital(r.vital_signs, "respiratory_rate"), "number"),
    Col("SpO2 (%)", lambda r, c: _vital(r.vital_signs, "spo2", "oxygen_saturation"), "number"),
    Col("Visit status", lambda r, c: label(r.status)),
    Col("Outcome", lambda r, c: label(r.disposition), meaning="Admission, discharge, referral..."),
    Col("Triage officer", lambda r, c: r.nurse_name),
]))

_add(Dataset("appointments", "Appointments", "Booked appointments.", Appointment, Appointment.scheduled_date, [
    Col("Appointment ID", lambda r, c: r.appointment_id), _pid(), _pname(),
    Col("Doctor", lambda r, c: r.doctor_name),
    Col("Date and time", lambda r, c: local(r.scheduled_date), "datetime"),
    Col("Duration (min)", lambda r, c: r.duration_minutes, "int"),
    Col("Type", lambda r, c: label(r.appointment_type)), Col("Status", lambda r, c: label(r.status)),
    Col("Reason", lambda r, c: r.reason, "long"), Col("Cancellation reason", lambda r, c: r.cancellation_reason, "long"),
    Col("Booked on", lambda r, c: local(r.created_at), "datetime"),
]))

_add(Dataset("consultations", "Consultations", "Doctor consultations and diagnoses.", Consultation,
             Consultation.consultation_date, [
    Col("Date", lambda r, c: local(r.consultation_date), "datetime"),
    Col("Month", lambda r, c: local(r.consultation_date).strftime("%Y-%m") if r.consultation_date else None),
    _pid(), _pname(), _hno(),
    Col("Doctor", lambda r, c: r.doctor_name), Col("Type", lambda r, c: label(r.consultation_type)),
    Col("Chief complaint", lambda r, c: r.chief_complaint, "long"),
    Col("Diagnosis", lambda r, c: r.diagnosis, "long"),
    Col("Assessment", lambda r, c: r.assessment, "long"),
    Col("Treatment plan", lambda r, c: r.treatment_plan, "long"),
    Col("Care notes", lambda r, c: r.care_notes, "long"),
]))

_add(Dataset("lab_requests", "Lab requests", "Tests ordered by doctors.", LabRequest, LabRequest.requested_date, [
    Col("Request ID", lambda r, c: r.request_id),
    Col("Requested", lambda r, c: local(r.requested_date), "datetime"), _pid(), _pname(),
    Col("Test", lambda r, c: r.test_type), Col("Test code", lambda r, c: r.test_code),
    Col("Priority", lambda r, c: label(r.priority)), Col("Status", lambda r, c: label(r.status)),
    Col("Requested by", lambda r, c: r.doctor_name),
    Col("Clinical indication", lambda r, c: r.clinical_indication, "long"),
]))

_add(Dataset("lab_results", "Lab results", "Results entered by the laboratory.", LabResult, LabResult.result_date, [
    Col("Result ID", lambda r, c: r.result_id), Col("Request ID", lambda r, c: r.request_id),
    Col("Completed", lambda r, c: local(r.completed_date or r.result_date), "datetime"), _pid(), _pname(),
    Col("Test", lambda r, c: r.test_type),
    Col("Value", lambda r, c: r.result_numeric, "number", "Numeric result, when the test has one"),
    Col("Unit", lambda r, c: r.result_unit),
    Col("Result (text)", lambda r, c: r.result_data, "long"),
    Col("Normal range", lambda r, c: r.reference_range or r.normal_range),
    Col("Flag", lambda r, c: label(r.abnormal_flag), meaning="Normal, Abnormal or Critical"),
    Col("Interpretation", lambda r, c: r.interpretation, "long"),
    Col("Technician", lambda r, c: r.technician_name),
]))

_add(Dataset("prescriptions", "Prescriptions", "Medicines prescribed and dispensed.", Prescription,
             Prescription.prescribed_date, [
    Col("Prescription ID", lambda r, c: r.prescription_id),
    Col("Prescribed", lambda r, c: local(r.prescribed_date), "datetime"),
    Col("Month", lambda r, c: local(r.prescribed_date).strftime("%Y-%m") if r.prescribed_date else None),
    _pid(), _pname(),
    Col("Medicine", lambda r, c: r.medication_name), Col("Dose", lambda r, c: r.dose),
    Col("Route", lambda r, c: label(r.route)), Col("Frequency", lambda r, c: label(r.frequency)),
    Col("Duration", lambda r, c: r.duration),
    Col("Quantity prescribed", lambda r, c: number(r.total_quantity), "number"),
    Col("Quantity dispensed", lambda r, c: r.dispensed_quantity, "int"),
    Col("Prescribed by", lambda r, c: r.doctor_name), Col("Status", lambda r, c: label(r.status)),
    Col("Dispensed", lambda r, c: local(r.dispensed_date), "datetime"),
    Col("Dispensed by", lambda r, c: r.dispensed_by_name),
]))

_add(Dataset("assignments", "Care assignments", "Nurses and surgeons assigned to patients.", Assignment,
             Assignment.assigned_date, [
    Col("Assignment ID", lambda r, c: r.assignment_id), Col("Assigned", lambda r, c: local(r.assigned_date), "datetime"),
    _pid(), _pname(), Col("Staff", lambda r, c: r.staff_name), Col("Role", lambda r, c: ROLE_LABELS.get(_v(r.staff_role), label(r.staff_role))),
    Col("Assigned by", lambda r, c: r.assigning_doctor), Col("Status", lambda r, c: label(r.status)),
    Col("Task", lambda r, c: r.task_description, "long"), Col("Care instructions", lambda r, c: r.care_instructions, "long"),
    Col("Start", lambda r, c: local(r.start_date), "datetime"), Col("End", lambda r, c: local(r.end_date), "datetime"),
]))

_add(Dataset("care_activities", "Care activities", "Nursing and surgical care given.", CareActivity,
             CareActivity.created_at, [
    Col("Date", lambda r, c: local(r.created_at), "datetime"), _pid(), _pname(),
    Col("Staff", lambda r, c: r.staff_name), Col("Role", lambda r, c: ROLE_LABELS.get(_v(r.staff_role), label(r.staff_role))),
    Col("Activity", lambda r, c: label(r.activity_type)), Col("Description", lambda r, c: r.description, "long"),
    Col("Observations", lambda r, c: r.observations, "long"), Col("Status", lambda r, c: label(r.status)),
]))

_add(Dataset("beds", "Beds", "Every bed and who is in it now.", Bed, Bed.label, [
    Col("Ward", lambda r, c: c.wards.get(r.ward_id)), Col("Bed", lambda r, c: r.label),
    Col("Status", lambda r, c: r.status), _pid("Patient in the bed now"), _pname(),
    Col("In bed since", lambda r, c: local(r.occupied_since), "datetime"),
    Col("Expected discharge", lambda r, c: as_date(r.expected_discharge), "date"),
    Col("Ready to go home", lambda r, c: yes_no(r.ready_to_go_home) if r.patient_id else None),
]))

_add(Dataset("free_care", "Free care", "Free Health Care enrolments.", FreeCareEnrolment, FreeCareEnrolment.created_at, [
    _pid(), _pname(), _hno(), Col("Programme", lambda r, c: r.programme),
    Col("Proof seen", lambda r, c: r.evidence), Col("Card / document number", lambda r, c: r.evidence_reference),
    Col("Covered from", lambda r, c: as_date(r.valid_from), "date"), Col("Covered until", lambda r, c: as_date(r.valid_until), "date"),
    Col("Status", lambda r, c: r.status), Col("Enrolled by", lambda r, c: r.enrolled_by_name),
]))

_add(Dataset("staff", "Staff", "Staff accounts (no passwords or sign-in secrets).", User, User.created_at, [
    Col("User ID", lambda r, c: r.user_id), Col("Full name", lambda r, c: r.full_name),
    Col("Username", lambda r, c: r.username), Col("Role", lambda r, c: ROLE_LABELS.get(r.role, label(r.role))),
    Col("Department", lambda r, c: c.departments.get(r.department_id)),
    Col("Email", lambda r, c: r.email), Col("Phone", lambda r, c: r.phone),
    Col("Active", lambda r, c: yes_no(r.is_active)), Col("Triage lead", lambda r, c: yes_no(r.is_triage_lead) if r.role == "TRIAGE" else None),
    Col("Two-step sign-in", lambda r, c: yes_no(bool(r.mfa_enabled_at)) if r.role == "ADMIN" else None),
    Col("Account created", lambda r, c: local(r.created_at), "datetime"),
]))

_add(Dataset("credentials", "Licences and training", "Staff licences, registrations and training, with expiry.",
             StaffCredential, StaffCredential.expires_on, [
    Col("Staff", lambda r, c: r.staff_name), Col("Role", lambda r, c: ROLE_LABELS.get((c.staff.get(r.user_id) or {}).get("role"))),
    Col("Type", lambda r, c: r.kind), Col("Name", lambda r, c: r.name), Col("Number", lambda r, c: r.number),
    Col("Issued by", lambda r, c: r.issuer), Col("Issued on", lambda r, c: as_date(r.issued_on), "date"),
    Col("Expires on", lambda r, c: as_date(r.expires_on), "date"),
    Col("Status", lambda r, c: _credential_state(r.expires_on)),
]))

def _training_state(r) -> str:
    if r.status in ("Enrolled", "In progress") and r.due_on and r.due_on < local(datetime.utcnow()).date().isoformat():
        return "Overdue"
    return {"Enrolled": "Not started"}.get(r.status, r.status or "Not started")


_add(Dataset("training", "Training progress", "Who has been given each training course, and who has finished it.",
             TrainingEnrolment, TrainingEnrolment.created_at, [
    Col("Course", lambda r, c: getattr(c.courses.get(r.course_id), "title", None)),
    Col("Course code", lambda r, c: getattr(c.courses.get(r.course_id), "code", None)),
    Col("Category", lambda r, c: getattr(c.courses.get(r.course_id), "category", None)),
    Col("Required", lambda r, c: yes_no(getattr(c.courses.get(r.course_id), "mandatory", None))),
    Col("Staff", lambda r, c: r.staff_name), Col("Role", lambda r, c: ROLE_LABELS.get(r.staff_role, label(r.staff_role))),
    Col("Given on", lambda r, c: local(r.created_at).date() if r.created_at else None, "date"), Col("Due", lambda r, c: as_date(r.due_on), "date"),
    Col("Started", lambda r, c: local(r.started_at), "datetime"), Col("Completed", lambda r, c: local(r.completed_at), "datetime"),
    Col("Status", lambda r, c: _training_state(r),
        meaning="Not started, In progress, Overdue, Awaiting approval, Completed or Withdrawn"),
    Col("Given how", lambda r, c: r.enrol_type, meaning="Automatic (by role, department or everyone) or Manual"),
    Col("Practical signed off", lambda r, c: local(r.practical_signed_at), "datetime"),
    Col("Approved by", lambda r, c: r.approved_by_name),
    Col("Final score %", lambda r, c: r.final_score, "int", "Final assessment, or the average of the quizzes"),
]))

_add(Dataset("shifts", "Rota and attendance", "Shifts, with clock-in and clock-out.", Shift, Shift.shift_date, [
    Col("Date", lambda r, c: as_date(r.shift_date), "date"), Col("Staff", lambda r, c: r.staff_name),
    Col("Role", lambda r, c: ROLE_LABELS.get(r.staff_role, label(r.staff_role))), Col("Shift", lambda r, c: r.shift_type),
    Col("Starts", lambda r, c: r.start_time), Col("Ends", lambda r, c: r.end_time), Col("Ward", lambda r, c: r.ward),
    Col("Status", lambda r, c: r.status),
    Col("Clocked in", lambda r, c: local(r.clock_in_at), "datetime"), Col("Clocked out", lambda r, c: local(r.clock_out_at), "datetime"),
]))

_add(Dataset("leave", "Leave", "Leave requests and decisions.", LeaveRequest, LeaveRequest.start_date, [
    Col("Staff", lambda r, c: r.staff_name), Col("Role", lambda r, c: ROLE_LABELS.get(r.staff_role, label(r.staff_role))),
    Col("Type", lambda r, c: r.leave_type), Col("From", lambda r, c: as_date(r.start_date), "date"),
    Col("To", lambda r, c: as_date(r.end_date), "date"),
    Col("Days", lambda r, c: _days(r.start_date, r.end_date), "int", "Calendar days, both ends included"),
    Col("Status", lambda r, c: r.status), Col("Decided by", lambda r, c: r.decided_by_name),
    Col("Reason", lambda r, c: r.reason, "long"),
]))

_add(Dataset("departments", "Departments", "Hospital departments.", Department, Department.name, [
    Col("Department ID", lambda r, c: r.department_id), Col("Name", lambda r, c: r.name), Col("Code", lambda r, c: r.code),
    Col("Location", lambda r, c: r.location), Col("Phone", lambda r, c: r.phone),
    Col("Head doctor", lambda r, c: (c.staff.get(r.head_doctor_id) or {}).get("name")),
    Col("Active", lambda r, c: yes_no(r.is_active)),
]))

_add(Dataset("drugs", "Medicines stock", "Medicines in the pharmacy.", Drug, Drug.name, [
    Col("Drug ID", lambda r, c: r.drug_id), Col("Medicine", lambda r, c: r.name), Col("Generic name", lambda r, c: r.generic_name),
    Col("Strength", lambda r, c: r.strength), Col("Form", lambda r, c: label(r.formulation)),
    Col("In stock", lambda r, c: r.quantity_in_stock, "int"), Col("Reorder level", lambda r, c: r.reorder_level, "int"),
    Col("Below reorder level", lambda r, c: yes_no((r.quantity_in_stock or 0) <= (r.reorder_level or 0))),
    Col("Unit cost", lambda r, c: r.unit_cost, "money"),
    Col("Stock value", lambda r, c: round((r.unit_cost or 0) * (r.quantity_in_stock or 0), 2) if r.unit_cost is not None else None, "money"),
    Col("Batch", lambda r, c: r.batch_number), Col("Expires", lambda r, c: as_date(r.expiration_date) or r.expiration_date),
    Col("Supplier", lambda r, c: r.supplier),
]))

_add(Dataset("supplies", "Supplies", "Medical supplies and consumables.", Supply, Supply.name, [
    Col("Supply ID", lambda r, c: r.supply_id), Col("Name", lambda r, c: r.name), Col("Unit", lambda r, c: r.unit),
    Col("In stock", lambda r, c: r.quantity_in_stock, "int"), Col("Reorder level", lambda r, c: r.reorder_level, "int"),
    Col("Expires", lambda r, c: as_date(r.expiration_date) or r.expiration_date), Col("Supplier", lambda r, c: r.supplier),
]))

_add(Dataset("equipment", "Equipment", "Equipment, its status and service dates.", Equipment, Equipment.name, [
    Col("Equipment", lambda r, c: r.name), Col("Type", lambda r, c: r.category), Col("Location", lambda r, c: r.location),
    Col("Serial number", lambda r, c: r.serial_number), Col("Status", lambda r, c: r.status),
    Col("Last serviced", lambda r, c: as_date(r.last_service_date), "date"),
    Col("Next service", lambda r, c: as_date(r.next_service_date), "date"),
    Col("Service every (days)", lambda r, c: r.service_interval_days, "int"),
]))

_add(Dataset("feedback", "Feedback", "Complaints and ideas from staff.", Feedback, Feedback.created_at, [
    Col("Feedback ID", lambda r, c: r.feedback_id), Col("Category", lambda r, c: label(r.category)),
    Col("Subject", lambda r, c: r.subject), Col("Message", lambda r, c: r.message, "long"),
    Col("From", lambda r, c: "Anonymous" if r.is_anonymous else r.submitted_by_name),
    Col("Role", lambda r, c: None if r.is_anonymous else ROLE_LABELS.get(r.submitted_by_role, label(r.submitted_by_role))),
    Col("Status", lambda r, c: label(r.status)), Col("Response", lambda r, c: r.admin_response, "long"),
    Col("Submitted", lambda r, c: local(r.created_at), "datetime"),
]))

_add(Dataset("audit_logs", "Audit log", "Who did what, newest first (up to 50,000 rows).", AuditLog, AuditLog.created_at, [
    Col("Time", lambda r, c: local(r.created_at), "datetime"), Col("Event", lambda r, c: label(r.event_type)),
    Col("User", lambda r, c: r.username), Col("Page or API", lambda r, c: r.endpoint), Col("Method", lambda r, c: r.method),
    Col("Result code", lambda r, c: r.status_code, "int", "200 = success, 4xx = refused, 5xx = error"),
    Col("Patient ID", lambda r, c: r.patient_id), Col("IP address", lambda r, c: r.ip_address),
    Col("Details", lambda r, c: r.details, "long"),
], newest_first=True, limit=50_000))

AUDIT_LOG_LIMIT = 50_000


def _credential_state(expires_on) -> str:
    d = as_date(expires_on)
    if not d:
        return "No expiry"
    left = (d - date.today()).days
    if left < 0:
        return "Expired"
    return "Expires soon" if left <= settings.CREDENTIAL_ALERT_DAYS else "Valid"


def _days(a, b) -> Optional[int]:
    da, db_ = as_date(a), as_date(b)
    return (db_ - da).days + 1 if da and db_ else None


# ── reading ────────────────────────────────────────────────────────────────────
def _rows(db: Session, hospital_id: str, key: str):
    ds = DATASETS[key]
    query = db.query(ds.model).filter(ds.model.hospital_id == hospital_id)
    query = query.order_by(ds.order.desc() if ds.newest_first else ds.order)
    return query.limit(ds.limit).all() if ds.limit else query.all()


def _context(db: Session, hospital_id: str) -> Context:
    ctx = Context()
    ctx.patients = {p.patient_id: p for p in db.query(Patient).filter(Patient.hospital_id == hospital_id)}
    ctx.staff = {u.user_id: {"name": u.full_name or u.username, "role": u.role}
                 for u in db.query(User).filter(User.hospital_id == hospital_id)}
    ctx.departments = {d.department_id: d.name for d in db.query(Department).filter(Department.hospital_id == hospital_id)}
    ctx.wards = {w.ward_id: w.name for w in db.query(Ward).filter(Ward.hospital_id == hospital_id)}
    ctx.courses = {t.course_id: t for t in db.query(TrainingCourse).filter(TrainingCourse.hospital_id == hospital_id)}
    return ctx


def _values(ds: Dataset, record, ctx: Context) -> list:
    out = []
    for col in ds.columns:
        value = col.get(record, ctx)
        value = _v(value)
        if col.kind == "datetime" and isinstance(value, datetime):
            value = value.replace(microsecond=0)
        out.append(value)
    return out


# ── Excel ──────────────────────────────────────────────────────────────────────
_FORMATS = {"date": "dd mmm yyyy", "datetime": "dd mmm yyyy hh:mm", "int": "0", "number": "0.##", "money": "#,##0.00"}
_THIN = Side(style="thin", color="E2E8F0")


def _safe_text(cell) -> None:
    # Free text such as "=HYPERLINK(...)" must stay text, never become a formula.
    if isinstance(cell.value, str) and cell.value[:1] in ("=", "+", "-", "@") and len(cell.value) > 1:
        cell.data_type = "s"


def _table_name(title: str) -> str:
    return "T_" + re.sub(r"[^A-Za-z0-9]", "", title)


def _write_dataset(wb: Workbook, ds: Dataset, records: list, ctx: Context):
    ws = wb.create_sheet(ds.title[:31])
    ws.sheet_properties.tabColor = BRAND
    headers = [c.header for c in ds.columns]
    ws.append(headers)
    widths = [max(len(h), 8) for h in headers]
    for record in records:
        values = _values(ds, record, ctx)
        ws.append(values)
        row = ws.max_row
        for i, (col, value) in enumerate(zip(ds.columns, values), start=1):
            cell = ws.cell(row=row, column=i)
            _safe_text(cell)
            if col.kind in _FORMATS and value is not None and not isinstance(value, str):
                cell.number_format = _FORMATS[col.kind]
            if col.kind == "long":
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            else:
                cell.alignment = Alignment(vertical="top")
            if value is not None:
                length = {"date": 11, "datetime": 17}.get(col.kind, len(str(value)))
                widths[i - 1] = max(widths[i - 1], min(length, 50 if col.kind == "long" else 40))

    for i, cell in enumerate(ws[1], start=1):
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=BRAND)
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        cell.border = Border(bottom=_THIN)
        ws.column_dimensions[get_column_letter(i)].width = widths[i - 1] + 2
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "B2" if ds.columns and ds.columns[0].header.endswith(("ID", "number", "Date", "Time")) else "A2"

    last = get_column_letter(len(headers))
    if records:
        table = Table(displayName=_table_name(ds.title), ref=f"A1:{last}{len(records) + 1}")
        table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True, showColumnStripes=False)
        ws.add_table(table)

    # Printing: landscape, one page wide, header row on every page.
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"
    ws.oddFooter.center.text = f"{ds.title} - page &P of &N"
    return ws


def _key_figures(db: Session, hospital_id: str, ctx: Context) -> list[tuple[str, list[tuple[str, Any]]]]:
    """Small ready-made tables for reports and slides."""
    figures: list[tuple[str, list[tuple[str, Any]]]] = []
    visits = db.query(Triage).filter(Triage.hospital_id == hospital_id).all()
    consults = db.query(Consultation).filter(Consultation.hospital_id == hospital_id).all()
    rx = db.query(Prescription).filter(Prescription.hospital_id == hospital_id).all()
    labs = db.query(LabRequest).filter(LabRequest.hospital_id == hospital_id).all()
    beds = db.query(Bed).filter(Bed.hospital_id == hospital_id).all()

    patients = list(ctx.patients.values())
    sexes = Counter(SEX_LABELS.get((p.gender or "").upper(), "Not recorded") for p in patients)
    figures.append(("Totals", [
        ("Patients registered", len(patients)),
        ("  of whom female", sexes.get("Female", 0)), ("  of whom male", sexes.get("Male", 0)),
        ("  children under five", sum(1 for p in patients if (age_years(p) is not None and age_years(p) < 5))),
        ("Visits", len(visits)), ("Consultations", len(consults)),
        ("Lab tests ordered", len(labs)), ("Prescriptions", len(rx)),
        ("Prescriptions dispensed", sum(1 for r in rx if _v(r.status) in ("dispensed", "completed"))),
        ("Staff accounts (active)", sum(1 for s in db.query(User).filter(User.hospital_id == hospital_id, User.is_active.is_(True)))),
        ("Beds (free / total)", f"{sum(1 for b in beds if b.status == 'Free')} / {len(beds)}"),
    ]))

    by_category = Counter(v.category or "Not triaged" for v in visits)
    figures.append(("Visits by triage category", [(f"{k} ({TRIAGE_COLOUR[k]})", by_category.get(k, 0)) for k in TRIAGE_ORDER]
                    + ([("Not triaged", by_category["Not triaged"])] if by_category.get("Not triaged") else [])))

    months = Counter(local(v.created_at).strftime("%Y-%m") for v in visits if v.created_at)
    figures.append(("Visits by month (last 12)", sorted(months.items())[-12:] or [("No visits yet", 0)]))

    diagnoses = Counter((c.diagnosis or "").strip().capitalize() for c in consults if (c.diagnosis or "").strip())
    figures.append(("Top 10 diagnoses", diagnoses.most_common(10) or [("No diagnoses recorded", 0)]))

    medicines = Counter((r.medication_name or "").strip() for r in rx if r.medication_name)
    figures.append(("Top 10 medicines prescribed", medicines.most_common(10) or [("None yet", 0)]))

    lab_status = Counter(label(r.status) or "Unknown" for r in labs)
    figures.append(("Lab tests by status", sorted(lab_status.items()) or [("None yet", 0)]))
    return figures


def build_xlsx(db: Session, hospital_id: str, hospital_name: str, keys: list[str]) -> bytes:
    ctx = _context(db, hospital_id)
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    summary.sheet_properties.tabColor = INK
    summary.sheet_view.showGridLines = False

    now = local(datetime.utcnow())
    summary["A1"] = hospital_name
    summary["A1"].font = Font(bold=True, size=18, color=BRAND)
    summary["A2"] = "Data export"
    summary["A2"].font = Font(bold=True, size=13, color=INK)
    summary["A3"] = f"Prepared {now:%d %B %Y at %H:%M} (hospital local time) from Welbody."
    summary["A4"] = "Confidential: contains patient information. Store securely; share only with those who need it."
    summary["A3"].font = Font(color=MUTED)
    summary["A4"].font = Font(color="B91C1C", bold=True)

    row = 6
    summary.cell(row=row, column=1, value="Contents").font = Font(bold=True, size=12, color=INK)
    row += 1
    for i, h in enumerate(("Sheet", "What it holds", "Rows"), start=1):
        c = summary.cell(row=row, column=i, value=h)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=BRAND)
    contents_rows = {}
    for key in keys:
        row += 1
        ds = DATASETS[key]
        link = summary.cell(row=row, column=1, value=ds.title)
        link.hyperlink = f"#'{ds.title[:31]}'!A1"
        link.font = Font(color="0563C1", underline="single")
        summary.cell(row=row, column=2, value=ds.description)
        contents_rows[key] = row
    row += 1
    dictionary_link = summary.cell(row=row, column=1, value="Data dictionary")
    dictionary_link.hyperlink = "#'Data dictionary'!A1"
    dictionary_link.font = Font(color="0563C1", underline="single")
    summary.cell(row=row, column=2, value="What every column means.")

    for key in keys:
        ds = DATASETS[key]
        records = _rows(db, hospital_id, key)
        _write_dataset(wb, ds, records, ctx)
        summary.cell(row=contents_rows[key], column=3, value=len(records))

    # Key figures, side by side in pairs of columns below the contents.
    row += 2
    summary.cell(row=row, column=1, value="Key figures").font = Font(bold=True, size=12, color=INK)
    row += 1
    for title, items in _key_figures(db, hospital_id, ctx):
        summary.cell(row=row, column=1, value=title).font = Font(bold=True, color=BRAND)
        row += 1
        for name, count in items:
            summary.cell(row=row, column=1, value=name)
            cell = summary.cell(row=row, column=3, value=count)
            cell.alignment = Alignment(horizontal="right")
            summary.cell(row=row, column=1).border = Border(bottom=_THIN)
            cell.border = Border(bottom=_THIN)
            row += 1
        row += 1

    summary.column_dimensions["A"].width = 34
    summary.column_dimensions["B"].width = 62
    summary.column_dimensions["C"].width = 12
    summary.page_setup.orientation = "portrait"
    summary.sheet_properties.pageSetUpPr.fitToPage = True
    summary.page_setup.fitToWidth = 1
    summary.page_setup.fitToHeight = 0

    # Data dictionary
    dd = wb.create_sheet("Data dictionary")
    dd.append(["Sheet", "Column", "Type", "Meaning"])
    for key in keys:
        ds = DATASETS[key]
        for col in ds.columns:
            kind = {"long": "Text", "text": "Text", "date": "Date", "datetime": "Date and time", "int": "Whole number",
                    "number": "Number", "money": "Amount (Leones)"}[col.kind]
            dd.append([ds.title, col.header, kind, col.meaning or ""])
    for cell in dd[1]:
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=BRAND)
    if dd.max_row > 1:
        t = Table(displayName="T_DataDictionary", ref=f"A1:D{dd.max_row}")
        t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
        dd.add_table(t)
    for col, width in zip("ABCD", (24, 26, 16, 70)):
        dd.column_dimensions[col].width = width
    dd.freeze_panes = "A2"

    wb.properties.title = f"{hospital_name} data export"
    wb.properties.creator = "Welbody"
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


# ── CSV ────────────────────────────────────────────────────────────────────────
def _csv_value(value, kind: str):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    if kind == "money" and isinstance(value, (int, float)):
        return f"{value:.2f}"
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@") and len(value) > 1:
        return "'" + value  # neutralise spreadsheet formulas (CSV injection)
    return value


def _csv_text(db: Session, hospital_id: str, key: str, ctx: Optional[Context] = None) -> str:
    ds = DATASETS[key]
    ctx = ctx or _context(db, hospital_id)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([c.header for c in ds.columns])
    for record in _rows(db, hospital_id, key):
        values = _values(ds, record, ctx)
        writer.writerow([_csv_value(v, c.kind) for v, c in zip(values, ds.columns)])
    # BOM so Excel opens UTF-8 names correctly.
    return "\ufeff" + out.getvalue()


def build_csv(db: Session, hospital_id: str, key: str) -> bytes:
    return _csv_text(db, hospital_id, key).encode("utf-8")


def _readme(keys: list[str]) -> str:
    lines = ["Welbody data export", "=" * 19, "",
             f"Prepared {local(datetime.utcnow()):%d %B %Y %H:%M} (hospital local time).",
             "Confidential: contains patient information.", "",
             "Dates are YYYY-MM-DD, times are hospital local time, amounts are in Leones.", ""]
    for key in keys:
        ds = DATASETS[key]
        lines += [f"{key}.csv - {ds.title}: {ds.description}"]
        lines += [f"    {c.header}" + (f": {c.meaning}" if c.meaning else "") for c in ds.columns]
        lines.append("")
    return "\r\n".join(lines)


def build_csv_zip(db: Session, hospital_id: str, keys: list[str]) -> bytes:
    ctx = _context(db, hospital_id)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("README.txt", _readme(keys))
        for key in keys:
            zf.writestr(f"{key}.csv", _csv_text(db, hospital_id, key, ctx))
    return buffer.getvalue()
