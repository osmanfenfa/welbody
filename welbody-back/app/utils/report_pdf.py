"""
The doctor's patient medical report (PDF), laid out for reading, printing and sharing.

Order: header, patient details, alerts (allergies in red text), current visit with triage
category and vital signs, medical and medication history, consultations (one block each),
laboratory results with normal ranges, prescriptions, earlier visits, care team, signature.
Colours are text colours only (no filled boxes); every page carries the patient's name, ID
and "Page X of Y".
"""
from datetime import date, datetime, timedelta
from io import BytesIO
from typing import Any, Iterable, Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (CondPageBreak, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

from app.core import clinical_forms as cf
from app.core.config import settings

BRAND = colors.HexColor("#0f766e")
INK = colors.HexColor("#0f172a")
MUTED = colors.HexColor("#64748b")
RULE = colors.HexColor("#e2e8f0")
RED = colors.HexColor("#dc2626")
TRIAGE_TEXT = {"Red": "#dc2626", "Orange": "#ea580c", "Yellow": "#a16207", "Green": "#15803d"}
FLAG_TEXT = {"critical": "#dc2626", "abnormal": "#ea580c", "high": "#ea580c", "low": "#ea580c", "normal": "#15803d"}

MARGIN = 16 * mm
WIDTH = A4[0] - 2 * MARGIN

_base = getSampleStyleSheet()
S = {
    "hospital": ParagraphStyle("hospital", parent=_base["Normal"], fontName="Helvetica-Bold", fontSize=10, textColor=BRAND),
    "title": ParagraphStyle("title", parent=_base["Title"], fontName="Helvetica-Bold", fontSize=17, leading=20,
                            textColor=INK, alignment=0, spaceAfter=0),
    "meta": ParagraphStyle("meta", parent=_base["Normal"], fontSize=8, leading=10, textColor=MUTED, alignment=2),
    "h2": ParagraphStyle("h2", parent=_base["Heading2"], fontName="Helvetica-Bold", fontSize=11, leading=14,
                         textColor=BRAND, spaceBefore=10, spaceAfter=4),
    "body": ParagraphStyle("body", parent=_base["BodyText"], fontSize=9, leading=12, textColor=INK),
    "label": ParagraphStyle("label", parent=_base["Normal"], fontSize=7, leading=9, textColor=MUTED),
    "value": ParagraphStyle("value", parent=_base["Normal"], fontSize=9, leading=11.5, textColor=INK),
    "cell": ParagraphStyle("cell", parent=_base["Normal"], fontSize=8, leading=10, textColor=INK),
    "th": ParagraphStyle("th", parent=_base["Normal"], fontName="Helvetica-Bold", fontSize=7.5, leading=9, textColor=MUTED),
    "alert": ParagraphStyle("alert", parent=_base["Normal"], fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=RED),
    "small": ParagraphStyle("small", parent=_base["Normal"], fontSize=7.5, leading=9.5, textColor=MUTED),
}


# ── small helpers ──────────────────────────────────────────────────────────────
def _local(dt) -> Optional[datetime]:
    if not isinstance(dt, datetime):
        return None
    if dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None) - (dt.utcoffset() or timedelta(0))
    return dt + timedelta(minutes=settings.LOCAL_UTC_OFFSET_MINUTES)


def when(value, with_time: bool = True) -> str:
    if value in (None, ""):
        return "—"
    if isinstance(value, datetime):
        d = _local(value)
        return d.strftime("%d %b %Y %H:%M") if with_time else d.strftime("%d %b %Y")
    if isinstance(value, date):
        return value.strftime("%d %b %Y")
    text = str(value)
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d").strftime("%d %b %Y")
    except ValueError:
        return text


def enum(value) -> str:
    if value in (None, ""):
        return ""
    text = str(getattr(value, "value", value)).replace("_", " ")
    return text[:1].upper() + text[1:] if (text.islower() or text.isupper()) else text


def esc(value) -> str:
    return escape(str(value)) if value not in (None, "") else "—"


def P(text, style="cell") -> Paragraph:
    return Paragraph(text, S[style])


def pv(value, style="cell") -> Paragraph:
    return Paragraph(esc(value), S[style])


def coloured(text: str, hex_colour: Optional[str], bold: bool = True) -> str:
    if not hex_colour:
        return f"<b>{escape(text)}</b>" if bold else escape(text)
    inner = f"<b>{escape(text)}</b>" if bold else escape(text)
    return f'<font color="{hex_colour}">{inner}</font>'


def section_title(text: str) -> list:
    return [CondPageBreak(30 * mm), Paragraph(escape(text), S["h2"])]


def grid(pairs: list[tuple[str, Any]], columns: int = 3) -> Table:
    """Label-over-value grid for details, without boxes."""
    cells = [[P(escape(k), "label"), (v if isinstance(v, Paragraph) else pv(v, "value"))] for k, v in pairs]
    rows = []
    for i in range(0, len(cells), columns):
        chunk = cells[i:i + columns]
        chunk += [[P(""), P("")]] * (columns - len(chunk))
        rows.append([Table([c[0:1], c[1:2]], colWidths=[WIDTH / columns - 4],
                           style=[("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                                  ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]) for c in chunk])
    t = Table(rows, colWidths=[WIDTH / columns] * columns)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return t


def table(headers: list[str], rows: list[list], fractions: list[float], empty: str = "None recorded.") -> Any:
    if not rows:
        return Paragraph(escape(empty), S["small"])
    data = [[P(escape(h), "th") for h in headers]]
    data += [[c if isinstance(c, Paragraph) else pv(c) for c in r] for r in rows]
    t = Table(data, colWidths=[WIDTH * f for f in fractions], repeatRows=1)
    t.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, BRAND),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def form_pairs(section_key: str, data: Optional[dict], skip: Iterable[str] = ()) -> list[tuple[str, str]]:
    """Filled fields of a record form, with labels and units from the form definition."""
    if not data:
        return []
    try:
        fields = cf.section(section_key)["fields"]
    except Exception:  # noqa: BLE001 - an unknown section just shows nothing
        return []
    out = []
    for fld in fields:
        if fld["key"] in skip:
            continue
        value = data.get(fld["key"])
        if value in (None, "", [], "Unknown") or fld.get("computed") and value is None:
            continue
        if isinstance(value, list):
            value = ", ".join(str(x) for x in value)
        if fld.get("type") == "date":
            value = when(value, False)
        unit = fld.get("unit")
        out.append((fld["label"], f"{value} {unit}" if unit else str(value)))
    return out


class _NumberedCanvas(canvas.Canvas):
    """Adds "Page X of Y" and the patient line to every page."""

    def __init__(self, *args, footer_left: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        self._pages = []
        self._footer_left = footer_left

    def showPage(self):
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._pages)
        for state in self._pages:
            self.__dict__.update(state)
            self.setFont("Helvetica", 7)
            self.setFillColor(MUTED)
            self.setStrokeColor(RULE)
            self.line(MARGIN, 12 * mm, A4[0] - MARGIN, 12 * mm)
            self.drawString(MARGIN, 8.5 * mm, self._footer_left)
            self.drawRightString(A4[0] - MARGIN, 8.5 * mm, f"Page {self._pageNumber} of {total}")
            super().showPage()
        super().save()


# ── the report ─────────────────────────────────────────────────────────────────
def build_patient_report(
    *,
    hospital_name: str,
    hospital_address: Optional[str],
    patient,
    record: dict,
    consultations: list,
    lab_requests: list,
    lab_results: list,
    prescriptions: list,
    assignments: list,
    free_care: list[str],
    author_name: str,
    author_role: str,
) -> bytes:
    now = _local(datetime.utcnow())
    full_name = " ".join(x for x in (patient.first_name, getattr(patient, "middle_name", None), patient.last_name) if x)
    report_no = f"RPT-{patient.patient_id}-{now:%Y%m%d%H%M}"
    header = record.get("patient") or {}
    sections = record.get("sections") or {}
    encounters = record.get("encounters") or []
    current = encounters[0] if encounters else None
    visit_sections = (current or {}).get("sections") or {}

    story: list = []

    # Header
    head = Table([[
        [P(escape(hospital_name), "hospital"),
         P(escape(hospital_address), "small") if hospital_address else P(""),
         Spacer(1, 3), P("Patient Medical Report", "title")],
        [P(f"Report no. {escape(report_no)}", "meta"), P(f"Prepared {now:%d %B %Y, %H:%M}", "meta"),
         P(f"By {escape(author_name)} ({escape(author_role)})", "meta")],
    ]], colWidths=[WIDTH * 0.62, WIDTH * 0.38])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("LINEBELOW", (0, 0), (-1, 0), 1.2, BRAND),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story += [head, Spacer(1, 8)]

    # Patient details
    age = header.get("age_years")
    age_text = (f"{int(age)} years" if age is not None and age >= 1 else
                f"{patient.age} {enum(patient.age_unit or 'years').lower()}" if patient.age is not None else None)
    story += section_title("Patient details")
    story.append(grid([
        ("Name", full_name), ("Patient ID", patient.patient_id), ("Hospital number", patient.hospital_number),
        ("Sex", header.get("sex") or enum(patient.gender)), ("Age", age_text), ("Date of birth", when(patient.date_of_birth, False)),
        ("Phone", patient.phone), ("Address", patient.address), ("Registered", when(patient.created_at, False)),
    ]))

    # Alerts
    allergy_items = ((sections.get("allergies") or {}).get("data") or [])
    allergy_text = "; ".join(
        f"{a.get('allergen')}" + (f" ({a.get('severity')})" if a.get("severity") not in (None, "", "Unknown") else "")
        + (f": {a.get('reaction')}" if a.get("reaction") else "")
        for a in allergy_items if isinstance(a, dict) and a.get("allergen") and a.get("status") != "Inactive"
    ) or (patient.allergies or "")
    alerts = []
    if allergy_text:
        alerts.append(Paragraph(f"⚠ Allergies: {escape(allergy_text)}", S["alert"]))
    else:
        alerts.append(Paragraph("No known allergies recorded.", S["body"]))
    if free_care:
        alerts.append(Paragraph(coloured(f"Free Health Care: {', '.join(free_care)}", "#15803d"), S["body"]))
    story += section_title("Alerts") + alerts

    # Current visit
    if current:
        colour = current.get("colour")
        category = current.get("category")
        cat_text = coloured(f"{colour} · {category}", TRIAGE_TEXT.get(colour)) if category else "Not triaged"
        story += section_title(f"Current visit ({current.get('encounter_number') or '—'})")
        story.append(grid([
            ("Arrived", when(current.get("created_at"))), ("Triage category", P(cat_text, "value")),
            ("TEWS score", current.get("tews")), ("Arrival", current.get("arrival_type")),
            ("Status", current.get("status")), ("Outcome", current.get("disposition")),
            ("Triaged by", current.get("triaged_by")),
        ]))
        vitals = form_pairs("vitals", (visit_sections.get("vitals") or {}).get("data"), skip=("notes", "glucose_unit"))
        if vitals:
            story.append(P("<b>Vital signs</b>", "body"))
            story.append(grid(vitals, columns=4))
        symptoms = (visit_sections.get("symptoms") or {}).get("data") or []
        if symptoms:
            story.append(P("<b>Presenting symptoms</b>", "body"))
            story.append(table(["Symptom", "Since", "Severity", "Progression"], [[
                s.get("other_symptom") or s.get("symptom"), s.get("duration") or s.get("onset"), s.get("severity"),
                s.get("progression")] for s in symptoms if isinstance(s, dict)], [0.4, 0.2, 0.2, 0.2]))
        danger = form_pairs("danger_signs", (visit_sections.get("danger_signs") or {}).get("data"))
        if danger:
            story.append(P("<b>Danger signs</b>", "body"))
            story.append(grid(danger, columns=2))

    # History
    history = form_pairs("medical_history", (sections.get("medical_history") or {}).get("data"))
    meds = [m for m in ((sections.get("medications") or {}).get("data") or []) if isinstance(m, dict)]
    if history or meds:
        story += section_title("Medical history")
        if history:
            story.append(grid(history, columns=2))
        if meds:
            story.append(P("<b>Medication history</b>", "body"))
            story.append(table(["Medicine", "Dose", "Frequency", "Route", "Status"], [[
                m.get("name"), m.get("dose"), m.get("frequency"), m.get("route"), m.get("status")] for m in meds],
                [0.3, 0.17, 0.2, 0.15, 0.18]))

    # Consultations
    story += section_title(f"Consultations ({len(consultations)})")
    if not consultations:
        story.append(P("No consultations recorded.", "small"))
    for c in consultations:
        lines = [P(f"<b>{escape(when(c.consultation_date))}</b> · {escape(c.doctor_name or '')}"
                   + (f" · {escape(enum(c.consultation_type))}" if c.consultation_type else ""), "body")]
        for title, value in (("Complaint", c.chief_complaint), ("History", c.history_of_present_illness),
                             ("Examination", c.physical_examination), ("Assessment", c.assessment),
                             ("Diagnosis", c.diagnosis), ("Plan", c.treatment_plan), ("Notes", c.care_notes)):
            if value:
                strong = title == "Diagnosis"
                lines.append(P(f"<font color='#64748b'>{title}:</font> " + (f"<b>{escape(value)}</b>" if strong else escape(value)), "body"))
        block = Table([[lines]], colWidths=[WIDTH])
        block.setStyle(TableStyle([("LINEBEFORE", (0, 0), (0, -1), 1.5, BRAND), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                                   ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        story.append(KeepTogether([block]))

    # Laboratory
    story += section_title(f"Laboratory results ({len(lab_results)})")
    lab_rows = []
    for r in lab_results:
        value = r.result_numeric if r.result_numeric is not None else r.result_data
        flag = (r.abnormal_flag or "").strip()
        flag_cell = P(coloured(enum(flag), FLAG_TEXT.get(flag.lower())), "cell") if flag else pv("")
        lab_rows.append([when(r.completed_date or r.result_date), r.test_type,
                         f"{value if value not in (None, '') else '—'} {r.result_unit or ''}".strip(),
                         r.reference_range or r.normal_range, flag_cell, r.interpretation])
    story.append(table(["Date", "Test", "Result", "Normal range", "Flag", "Comment"], lab_rows,
                       [0.15, 0.2, 0.15, 0.15, 0.1, 0.25], "No results yet."))
    waiting = [r for r in lab_requests if enum(r.status).lower() not in ("completed", "cancelled")]
    if waiting:
        story.append(Spacer(1, 4))
        story.append(P("<b>Waiting for results</b>", "body"))
        story.append(table(["Requested", "Test", "Priority", "Status"],
                           [[when(r.requested_date), r.test_type, enum(r.priority), enum(r.status)] for r in waiting],
                           [0.2, 0.4, 0.2, 0.2]))

    # Prescriptions
    story += section_title(f"Prescriptions ({len(prescriptions)})")
    story.append(table(["Date", "Medicine", "Dose and route", "How often / how long", "Status"], [[
        when(rx.prescribed_date, False), rx.medication_name, f"{rx.dose or ''} {enum(rx.route)}".strip(),
        " · ".join(x for x in (enum(rx.frequency), rx.duration) if x), enum(rx.status)] for rx in prescriptions],
        [0.13, 0.27, 0.2, 0.25, 0.15], "No prescriptions."))

    # Earlier visits
    if len(encounters) > 1:
        story += section_title("Earlier visits")
        story.append(table(["Date", "Visit", "Triage", "Outcome"], [[
            when(e.get("created_at"), False), e.get("encounter_number"),
            P(coloured(f"{e.get('colour')} · {e.get('category')}", TRIAGE_TEXT.get(e.get("colour"))), "cell")
            if e.get("category") else pv("—"),
            e.get("disposition") or e.get("status")] for e in encounters[1:]], [0.18, 0.27, 0.3, 0.25]))

    # Care team
    if assignments:
        story += section_title("Care team")
        story.append(table(["Since", "Staff", "Role", "Task", "Status"], [[
            when(a.assigned_date, False), a.staff_name, enum(a.staff_role), a.task_description, enum(a.status)]
            for a in assignments], [0.13, 0.22, 0.13, 0.37, 0.15]))

    # Signature
    sign = Table([[
        [P("Reported by", "label"), P(f"<b>{escape(author_name)}</b>", "value"), P(escape(author_role), "small")],
        [P("Signature", "label"), Spacer(1, 16), P("_______________________________", "small")],
        [P("Date", "label"), P(f"{now:%d %B %Y}", "value")],
        [P("Hospital stamp", "label"), Spacer(1, 30)],
    ]], colWidths=[WIDTH * 0.28, WIDTH * 0.3, WIDTH * 0.17, WIDTH * 0.25])
    sign.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("LINEABOVE", (0, 0), (-1, 0), 0.6, RULE), ("TOPPADDING", (0, 0), (-1, -1), 8)]))
    story += [Spacer(1, 14), KeepTogether([sign]), Spacer(1, 8),
              P("This report contains confidential medical information. Share it only with people involved in the "
                "patient's care or with the patient's consent.", "small")]

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=14 * mm,
                            bottomMargin=18 * mm, title=f"Medical report - {full_name}", author=author_name,
                            subject=report_no)
    footer = f"Confidential · {full_name} · {patient.patient_id}"
    doc.build(story, canvasmaker=lambda *a, **k: _NumberedCanvas(*a, footer_left=footer, **k))
    return buffer.getvalue()
