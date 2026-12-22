"""
Bulk upload of medicines into the drug inventory from an Excel (.xlsx) or CSV file.

The file is checked first (dry run) so the pharmacist sees every row's outcome
(new medicine, stock added to an existing one, or an error) before anything is
saved. Importing applies the valid rows in one transaction and skips rows with errors.

A row matches an existing medicine of the hospital when name, strength and
formulation are the same (ignoring case and spacing). For a match the file's
quantity is added to the stock (a delivery), or replaces it in "replace" mode;
other non-empty columns update the record.
"""
import csv
import io
import re
from datetime import date, datetime
from typing import Optional

from fastapi import HTTPException, status
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy.orm import Session

from app.models.drug import Drug
from app.services.pharmacy_service import PharmacyService, _utcnow

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000

# column -> (heading in the template, max length or None for integers)
COLUMNS = {
    "name": ("Name", 120),
    "generic_name": ("Generic name", 120),
    "brand": ("Brand", 120),
    "strength": ("Strength", 50),
    "formulation": ("Formulation", 80),
    "unit": ("Unit", 20),
    "quantity_in_stock": ("Quantity", None),
    "reorder_level": ("Reorder level", None),
    "batch_number": ("Batch number", 80),
    "expiration_date": ("Expiry date", 50),
    "supplier": ("Supplier", 150),
    "location": ("Location", 150),
    "notes": ("Notes", 1000),
}

# Other headings people commonly use for the same columns.
ALIASES = {
    "drug": "name", "drug_name": "name", "medicine": "name", "medicine_name": "name", "medication": "name",
    "item": "name", "product": "name", "generic": "generic_name", "brand_name": "brand",
    "dose": "strength", "dosage": "strength", "form": "formulation", "dosage_form": "formulation",
    "quantity": "quantity_in_stock", "qty": "quantity_in_stock", "stock": "quantity_in_stock",
    "stock_quantity": "quantity_in_stock", "quantity_received": "quantity_in_stock",
    "reorder": "reorder_level", "reorder_point": "reorder_level", "minimum_stock": "reorder_level",
    "min_stock": "reorder_level", "batch": "batch_number", "batch_no": "batch_number", "lot": "batch_number",
    "lot_number": "batch_number", "expiry": "expiration_date", "expiry_date": "expiration_date",
    "expiration": "expiration_date", "exp_date": "expiration_date", "expires": "expiration_date",
    "vendor": "supplier", "store": "location", "shelf": "location", "comment": "notes", "comments": "notes",
}

EXAMPLES = [
    ["Paracetamol", "Paracetamol", "Panadol", "500mg", "tablet", "tablet", 1000, 200, "PCM2401", "2027-06-30", "Emzor", "Shelf A1", ""],
    ["Amoxicillin", "Amoxicillin", "", "250mg", "capsule", "capsule", 500, 100, "AMX2311", "2027-01-31", "", "Shelf A2", ""],
    ["Oral Rehydration Salts", "ORS", "", "20.5g", "sachet", "sachet", 300, 50, "", "2028-03-31", "UNICEF", "Store 2", "Low osmolarity"],
]


def _bad(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def _key(heading) -> Optional[str]:
    text = re.sub(r"[^a-z0-9]+", "_", str(heading or "").strip().lower()).strip("_")
    text = text.rstrip("_")
    if text in COLUMNS:
        return text
    for column, (title, _) in COLUMNS.items():
        if text == re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_"):
            return column
    return ALIASES.get(text)


def _match_key(name: Optional[str], strength: Optional[str], formulation: Optional[str]) -> tuple:
    norm = lambda v: re.sub(r"\s+", "", (v or "").lower())  # noqa: E731
    return norm(name), norm(strength), norm(formulation)


# ── Reading the file ────────────────────────────────────────────────────────
def _rows_from_xlsx(data: bytes) -> list[list]:
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise _bad("This Excel file could not be read. Save it as .xlsx and try again.") from None
    try:
        ws = wb.worksheets[0]
        rows = []
        for row in ws.iter_rows(values_only=True):
            rows.append(list(row))
            if len(rows) > MAX_ROWS + 1:
                break
        return rows
    finally:
        wb.close()


def _rows_from_csv(data: bytes) -> list[list]:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = []
    for row in csv.reader(io.StringIO(text), dialect):
        rows.append(row)
        if len(rows) > MAX_ROWS + 1:
            break
    return rows


def read_rows(data: bytes) -> list[list]:
    if not data:
        raise _bad("The file is empty.")
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="The file is larger than 5 MB.")
    rows = _rows_from_xlsx(data) if data[:4] == b"PK\x03\x04" else _rows_from_csv(data)
    rows = [r for r in rows if any(str(v).strip() for v in r if v is not None)]
    if not rows:
        raise _bad("The file has no rows.")
    if len(rows) > MAX_ROWS + 1:
        raise _bad(f"The file has more than {MAX_ROWS} medicines. Split it into smaller files.")
    return rows


# ── Checking each row ───────────────────────────────────────────────────────
def _text(value, limit: int) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = " ".join(str(value).split())
    return text[:limit] if text else None


def _integer(value, label: str, errors: list) -> Optional[int]:
    if value is None or str(value).strip() == "":
        return None
    try:
        number = float(str(value).replace(",", "").strip())
    except ValueError:
        errors.append(f"{label} must be a number")
        return None
    if number < 0 or not number.is_integer():
        errors.append(f"{label} must be a whole number of 0 or more")
        return None
    return int(number)


def _expiry(value, errors: list) -> Optional[str]:
    if value is None or str(value).strip() == "":
        return None
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%m/%Y", "%Y-%m", "%b %Y", "%B %Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    errors.append(f"Expiry date '{text[:20]}' is not a date (use YYYY-MM-DD)")
    return None


def analyse(db: Session, hospital_id: str, data: bytes, mode: str) -> dict:
    """Check every row. Returns the summary and per-row plan (nothing is saved)."""
    rows = read_rows(data)
    header, body = rows[0], rows[1:]
    columns = [_key(h) for h in header]
    if "name" not in columns:
        raise _bad("The first row must contain the column headings, including 'Name'. Download the template to see them.")
    ignored = [str(h) for h, col in zip(header, columns) if h not in (None, "") and col is None]

    existing = {
        _match_key(d.name, d.strength, d.formulation): d
        for d in db.query(Drug).filter(Drug.hospital_id == hospital_id)
    }
    seen: dict[tuple, int] = {}
    plan = []
    for offset, raw in enumerate(body):
        row_number = offset + 2  # spreadsheet row, counting the heading row
        values = {}
        errors: list[str] = []
        for col, value in zip(columns, raw):
            if col is None or col in values:
                continue
            _, limit = COLUMNS[col]
            if col in ("quantity_in_stock", "reorder_level"):
                values[col] = _integer(value, COLUMNS[col][0], errors)
            elif col == "expiration_date":
                values[col] = _expiry(value, errors)
            else:
                values[col] = _text(value, limit)
        if not values.get("name"):
            errors.append("Name is required")

        key = _match_key(values.get("name"), values.get("strength"), values.get("formulation"))
        if values.get("name") and key in seen:
            errors.append(f"Same medicine as row {seen[key]}")
        elif values.get("name"):
            seen[key] = row_number

        match = existing.get(key)
        qty = values.get("quantity_in_stock")
        entry = {
            "row": row_number,
            "name": values.get("name"),
            "strength": values.get("strength"),
            "formulation": values.get("formulation"),
            "quantity": qty,
            "errors": errors,
            "action": "error" if errors else ("update" if match else "create"),
            "drug_id": match.drug_id if match else None,
            "current_stock": match.quantity_in_stock if match else None,
            "new_stock": None,
            "_values": values,
        }
        if not errors:
            if match:
                if qty is None:
                    entry["new_stock"] = match.quantity_in_stock
                else:
                    entry["new_stock"] = qty if mode == "replace" else (match.quantity_in_stock or 0) + qty
            else:
                entry["new_stock"] = qty or 0
        plan.append(entry)

    summary = {
        "rows": len(plan),
        "create": sum(1 for p in plan if p["action"] == "create"),
        "update": sum(1 for p in plan if p["action"] == "update"),
        "errors": sum(1 for p in plan if p["action"] == "error"),
        "ignored_columns": ignored,
        "mode": mode,
    }
    return {"summary": summary, "rows": plan}


def apply(db: Session, hospital_id: str, analysis: dict) -> dict:
    """Save the valid rows of an analysis in one transaction."""
    now = _utcnow()
    created = updated = 0
    for entry in analysis["rows"]:
        if entry["action"] == "error":
            continue
        values = {k: v for k, v in entry.pop("_values").items() if v is not None}
        values.pop("quantity_in_stock", None)
        if entry["action"] == "update":
            drug = PharmacyService.get_drug(db, hospital_id, entry["drug_id"], lock=True)
            if drug is None:  # removed since the check; treat as new
                entry["action"] = "create"
            else:
                for field, value in values.items():
                    setattr(drug, field, value)
                drug.quantity_in_stock = entry["new_stock"]
                drug.is_available = drug.quantity_in_stock > 0
                drug.updated_at = now
                updated += 1
                continue
        values.setdefault("reorder_level", 0)
        db.add(Drug(
            drug_id=PharmacyService.generate_drug_id(),
            hospital_id=hospital_id,
            quantity_in_stock=entry["new_stock"],
            is_available=entry["new_stock"] > 0,
            **values,
        ))
        created += 1
    db.commit()
    return {"created": created, "updated": updated, "skipped": analysis["summary"]["errors"]}


def public(analysis: dict) -> dict:
    """The analysis without internal fields, for the API response."""
    return {
        "summary": analysis["summary"],
        "rows": [{k: v for k, v in r.items() if not k.startswith("_")} for r in analysis["rows"]],
    }


# ── Template ────────────────────────────────────────────────────────────────
def template(fmt: str) -> bytes:
    headings = [title for title, _ in COLUMNS.values()]
    if fmt == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(headings)
        writer.writerows(EXAMPLES)
        return ("\ufeff" + out.getvalue()).encode("utf-8")
    wb = Workbook()
    ws = wb.active
    ws.title = "Medicines"
    ws.append(headings)
    for row in EXAMPLES:
        ws.append(row)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0F766E")
    for i, title in enumerate(headings, start=1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = max(14, len(title) + 4)
    ws.freeze_panes = "A2"
    notes = wb.create_sheet("How to fill")
    for line in [
        ["Only 'Name' is required. Delete the example rows before uploading."],
        ["Quantity: units received. For a medicine already in stock it is added to the current stock,"],
        ["unless you choose 'Replace stock' when uploading."],
        ["A row matches an existing medicine when Name, Strength and Formulation are the same."],
        ["Expiry date: YYYY-MM-DD (e.g. 2027-06-30), or an Excel date."],
        [f"Up to {MAX_ROWS} medicines per file; .xlsx or .csv."],
    ]:
        notes.append(line)
    notes.column_dimensions["A"].width = 100
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
