"""
Adding many staff at once from an Excel (.xlsx) or CSV file, for a new hospital moving
from paper or a spreadsheet.

Each row: Full name and Role are required; Username, Phone, Email, Department, Licence
number and Licence expiry are optional. A missing username is made from the name. The
upload is checked first (dry run); saving creates the accounts that passed, each with a
temporary password shown once to the admin (to print as sign-in slips). A licence number
also adds a Licence record (with its expiry) to the person's licences and training.
"""
import csv
import io
import re
import secrets
from datetime import date, datetime
from typing import Optional
from uuid import uuid4

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy.orm import Session

from app.core import password_policy
from app.core.security import STAFF_ROLES, normalize_role
from app.db.tenant import system_access
from app.models.department import Department
from app.models.operations import StaffCredential
from app.models.user import User
from app.services.drug_import_service import _bad, _rows_from_csv, _rows_from_xlsx
from app.services.ops_common import new_id
from app.utils.auth_utils import hash_password

MAX_ROWS = 500
MAX_BYTES = 2 * 1024 * 1024

COLUMNS = {
    "full_name": "Full name", "role": "Role", "username": "Username", "phone": "Phone", "email": "Email",
    "department": "Department", "licence_number": "Licence number", "licence_expiry": "Licence expiry",
}
ALIASES = {
    "name": "full_name", "staff_name": "full_name", "fullname": "full_name", "position": "role", "job": "role",
    "cadre": "role", "user": "username", "user_name": "username", "telephone": "phone", "mobile": "phone",
    "phone_number": "phone", "e_mail": "email", "ward": "department", "unit": "department",
    "licence": "licence_number", "license": "licence_number", "license_number": "licence_number",
    "registration_number": "licence_number", "pin": "licence_number",
    "license_expiry": "licence_expiry", "expiry": "licence_expiry", "licence_expires": "licence_expiry",
}
ROLE_WORDS = {
    "doctor": "DOCTOR", "medical officer": "DOCTOR", "mo": "DOCTOR", "physician": "DOCTOR",
    "attending doctor": "ATTENDING_DOCTOR", "attending": "ATTENDING_DOCTOR", "house officer": "ATTENDING_DOCTOR",
    "nurse": "NURSE", "midwife": "NURSE", "staff nurse": "NURSE", "sechn": "NURSE", "srn": "NURSE",
    "surgeon": "SURGEON", "triage": "TRIAGE", "triage officer": "TRIAGE", "triage nurse": "TRIAGE",
    "lab": "LAB_TECHNICIAN", "lab technician": "LAB_TECHNICIAN", "laboratory technician": "LAB_TECHNICIAN",
    "lab scientist": "LAB_TECHNICIAN", "pharmacist": "PHARMACIST", "pharmacy": "PHARMACIST",
    "pharmacy technician": "PHARMACIST", "dispenser": "PHARMACIST",
}
EXAMPLES = [
    ["Fatmata Koroma", "Nurse", "", "076 123 456", "", "Maternity", "SLNMC-12345", "2027-12-31"],
    ["Dr Mohamed Kamara", "Doctor", "mkamara", "+232 77 555 010", "m.kamara@example.org", "Internal Medicine", "MDC-0456", ""],
    ["Ibrahim Sesay", "Lab technician", "", "", "", "Laboratory", "", ""],
]
_WORDS = ("river", "mango", "lantern", "harbour", "cotton", "pepper", "palm", "breeze", "anchor", "kola",
          "market", "sunrise", "canoe", "valley", "forest", "lagoon", "orange", "bridge", "garden", "drum")


def _key(heading) -> Optional[str]:
    text = re.sub(r"[^a-z0-9]+", "_", str(heading or "").strip().lower()).strip("_")
    if text in COLUMNS:
        return text
    for column, title in COLUMNS.items():
        if text == re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_"):
            return column
    return ALIASES.get(text)


def _text(value, limit: int) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text[:limit] or None


def _role(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    text = value.strip().lower().replace("_", " ")
    if text in ROLE_WORDS:
        return ROLE_WORDS[text]
    role = normalize_role(value)
    return role if role in STAFF_ROLES else None


def _date(value) -> Optional[str]:
    if value in (None, ""):
        return None
    if isinstance(value, (datetime, date)):
        return (value.date() if isinstance(value, datetime) else value).isoformat()
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(text)


def _username_from(name: str, taken: set[str]) -> str:
    parts = [p for p in re.sub(r"[^a-z ]+", "", name.lower().replace("dr ", "")).split() if p]
    base = (parts[0][0] + parts[-1]) if len(parts) > 1 else (parts[0] if parts else "staff")
    base = base[:20] or "staff"
    candidate, n = base, 1
    while candidate in taken:
        n += 1
        candidate = f"{base}{n}"
    return candidate


def temporary_password(personal: list[str]) -> str:
    while True:
        words = [secrets.choice(_WORDS) for _ in range(3)]
        pw = f"{words[0]}-{words[1]}-{secrets.randbelow(9000) + 1000}-{words[2]}"
        if not password_policy.problems(pw, personal):
            return pw


def read_rows(data: bytes) -> list[list]:
    if not data:
        raise _bad("The file is empty.")
    if len(data) > MAX_BYTES:
        raise _bad("The file is larger than 2 MB.")
    rows = _rows_from_xlsx(data) if data[:4] == b"PK\x03\x04" else _rows_from_csv(data)
    rows = [r for r in rows if any(str(v).strip() for v in r if v is not None)]
    if len(rows) < 2:
        raise _bad("The file has no staff rows under the headings.")
    if len(rows) > MAX_ROWS + 1:
        raise _bad(f"The file has more than {MAX_ROWS} staff. Split it into smaller files.")
    return rows


def analyse(db: Session, hospital_id: str, data: bytes) -> dict:
    rows = read_rows(data)
    keys = [_key(h) for h in rows[0]]
    if "full_name" not in keys or "role" not in keys:
        raise _bad("The first row must have the headings, including 'Full name' and 'Role'. Download the template.")
    with system_access(db):  # usernames are unique across all hospitals
        taken = {u.lower() for (u,) in db.query(User.username)}
    departments = {}
    for d in db.query(Department).filter((Department.hospital_id == hospital_id) | (Department.hospital_id.is_(None))):
        departments[d.name.strip().lower()] = d.department_id
        departments[d.code.strip().lower()] = d.department_id
    out, in_file = [], set()
    for i, raw in enumerate(rows[1:], start=2):
        values = {k: raw[j] if j < len(raw) else None for j, k in enumerate(keys) if k}
        errors: list[str] = []
        name = _text(values.get("full_name"), 200)
        role_text = _text(values.get("role"), 60)
        role = _role(role_text)
        if not name:
            errors.append("Full name is missing")
        if not role:
            errors.append(f"Role '{role_text or ''}' is not known (use Doctor, Attending doctor, Nurse, Surgeon, "
                          "Triage officer, Lab technician or Pharmacist)")
        username = (_text(values.get("username"), 100) or "").lower() or None
        if username:
            if not re.fullmatch(r"[a-z0-9._-]{3,100}", username):
                errors.append("Username: 3 or more letters, numbers, dots, dashes or underscores")
            elif username in taken or username in in_file:
                errors.append(f"Username '{username}' is already used")
        elif name:
            username = _username_from(name, taken | in_file)
        if username:
            in_file.add(username)
        email = _text(values.get("email"), 200)
        if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            errors.append("Email does not look right")
        dept_text = _text(values.get("department"), 100)
        dept_id = departments.get(dept_text.lower()) if dept_text else None
        warnings = [f"Department '{dept_text}' not found: left empty"] if dept_text and not dept_id else []
        licence = _text(values.get("licence_number"), 100)
        try:
            expiry = _date(values.get("licence_expiry"))
        except ValueError as bad:
            errors.append(f"Licence expiry '{bad}' is not a date (use YYYY-MM-DD)")
            expiry = None
        out.append({"row": i, "full_name": name, "role": role, "username": username,
                    "phone": _text(values.get("phone"), 50), "email": email, "department": dept_text,
                    "licence_number": licence, "licence_expiry": expiry, "errors": errors, "warnings": warnings,
                    "_department_id": dept_id})
    ok = [r for r in out if not r["errors"]]
    return {"summary": {"rows": len(out), "create": len(ok), "errors": len(out) - len(ok)}, "rows": out}


def apply(db: Session, hospital_id: str, analysis: dict) -> list[dict]:
    """Create the accounts that passed. Returns username and temporary password, shown once."""
    created = []
    for r in analysis["rows"]:
        if r["errors"]:
            continue
        password = temporary_password([r["username"], r["full_name"]])
        user = User(user_id=f"USR-{uuid4().hex[:8].upper()}", username=r["username"], hashed_password=hash_password(password),
                    role=r["role"], email=r["email"], full_name=r["full_name"], phone=r["phone"],
                    hospital_id=hospital_id, department_id=r["_department_id"], is_active=True)
        db.add(user)
        if r["licence_number"]:
            db.flush()  # the user row first: the licence refers to it
            db.add(StaffCredential(credential_id=new_id("CRD"), hospital_id=hospital_id, user_id=user.user_id,
                                   staff_name=r["full_name"], kind="Licence", name="Professional licence",
                                   number=r["licence_number"], expires_on=r["licence_expiry"]))
        created.append({"row": r["row"], "full_name": r["full_name"], "role": r["role"], "username": r["username"],
                        "user_id": user.user_id, "temporary_password": password})
    db.commit()
    return created


def public(analysis: dict) -> dict:
    return {"summary": analysis["summary"],
            "rows": [{k: v for k, v in r.items() if not k.startswith("_")} for r in analysis["rows"]]}


def template(fmt: str) -> bytes:
    headings = list(COLUMNS.values())
    if fmt == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(headings)
        writer.writerows(EXAMPLES)
        return ("\ufeff" + out.getvalue()).encode("utf-8")
    wb = Workbook()
    ws = wb.active
    ws.title = "Staff"
    ws.append(headings)
    for row in EXAMPLES:
        ws.append(row)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0F766E")
    for i, title in enumerate(headings, start=1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = max(16, len(title) + 6)
    ws.freeze_panes = "A2"
    notes = wb.create_sheet("How to fill")
    for line in (
        "Full name and Role are required. Delete the example rows before uploading.",
        "Role: Doctor, Attending doctor, Nurse (or Midwife), Surgeon, Triage officer, Lab technician, Pharmacist.",
        "Username: optional; made from the name when empty (e.g. fkoroma).",
        "Department: the name or code of a department set up in Welbody (optional).",
        "Licence number and expiry: optional; they are added to the person's licences and training.",
        "Each new account gets a temporary password, shown once after the upload, to give to the person.",
        f"Up to {MAX_ROWS} staff per file; .xlsx or .csv.",
    ):
        notes.append([line])
    notes.column_dimensions["A"].width = 110
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
