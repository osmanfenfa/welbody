"""PDF documents: patient ID card, staff ID cards (with sign-in QR), medication list, patient report."""
from datetime import datetime
from io import BytesIO
from typing import Iterable, Optional
from xml.sax.saxutils import escape

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import code128
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch, mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BRAND = colors.HexColor("#0f766e")
INK = colors.HexColor("#0f172a")
MUTED = colors.HexColor("#64748b")
RULE = colors.HexColor("#cbd5e1")

# ID-1 / CR80: the size of a bank card, which card holders and lanyards fit.
CARD_W, CARD_H = 85.6 * mm, 53.98 * mm


def _fmt_date(value) -> str:
    if not value:
        return "N/A"
    if isinstance(value, datetime):
        return value.strftime("%d %b %Y")
    return str(value)


def _fit(c: canvas.Canvas, text: str, font: str, size: float, max_width: float) -> float:
    """Largest font size <= size at which text fits in max_width."""
    while size > 5 and c.stringWidth(text, font, size) > max_width:
        size -= 0.5
    return size


# ── Shared card pieces ──────────────────────────────────────────────────────
CARD_TINT = colors.HexColor("#f0fdfa")


def _ellipsize(c: canvas.Canvas, text: str, font: str, size: float, max_width: float) -> str:
    if c.stringWidth(text, font, size) <= max_width:
        return text
    while text and c.stringWidth(text + "…", font, size) > max_width:
        text = text[:-1]
    return text.rstrip() + "…"


def _wrap(c: canvas.Canvas, text: str, font: str, size: float, max_width: float, max_lines: int) -> list[str]:
    """Word-wrap text into at most max_lines lines; the last line is ellipsized."""
    words = " ".join(str(text).split()).split(" ")
    lines: list[str] = []
    current = ""
    for i, word in enumerate(words):
        trial = f"{current} {word}".strip()
        if c.stringWidth(trial, font, size) <= max_width or not current:
            current = trial
            continue
        lines.append(current)
        current = word
        if len(lines) == max_lines - 1:
            current = " ".join(words[i:])
            break
    if current:
        lines.append(current)
    lines = lines[:max_lines]
    if lines:
        lines[-1] = _ellipsize(c, lines[-1], font, size, max_width)
    return lines


def _card_header(c: canvas.Canvas, hospital_name: str, label: str) -> None:
    """Teal band across the top: hospital name on the left, card type on the right."""
    pad = 4 * mm
    band = 10 * mm
    c.setFillColor(BRAND)
    c.rect(0, CARD_H - band, CARD_W, band, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 6)
    label_w = c.stringWidth(label, "Helvetica-Bold", 6)
    c.drawRightString(CARD_W - pad, CARD_H - 6.1 * mm, label)
    title = (hospital_name or "Welbody").upper()
    room = CARD_W - 2 * pad - label_w - 3 * mm
    size = _fit(c, title, "Helvetica-Bold", 8.5, room)
    c.setFont("Helvetica-Bold", size)
    c.drawString(pad, CARD_H - 6.3 * mm, _ellipsize(c, title, "Helvetica-Bold", size, room))


def _field(c: canvas.Canvas, x: float, y: float, label: str, value: str, width: float,
           value_size: float = 7.5, lines: int = 1) -> float:
    """Small grey label with its value under it. Returns the y below the field."""
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 5)
    c.drawString(x, y, label.upper())
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", value_size)
    pt = 0.3528 * mm                      # one point, in card units
    y -= value_size * 0.72 * pt + 1.1 * mm  # value cap height plus a small gap
    for i, line in enumerate(_wrap(c, value or "—", "Helvetica-Bold", value_size, width, lines)):
        if i:
            y -= value_size * 1.2 * pt
        c.drawString(x, y, line)
    return y - 3.3 * mm                   # baseline for the next label


# ── Patient ID card ─────────────────────────────────────────────────────────
def generate_patient_id_card_pdf(
    patient_id: str,
    full_name: str,
    gender: Optional[str] = None,
    date_of_birth: Optional[str] = None,
    priority: Optional[str] = None,  # kept for callers; not printed on the card
    hospital_name: Optional[str] = None,
    phone: Optional[str] = None,
    registered: Optional[datetime] = None,
    address: Optional[str] = None,
) -> bytes:
    """Bank-card sized patient card:

        [ HOSPITAL NAME                       PATIENT ID CARD ]
          Full Name
          PAT-20261222-0001
          GENDER        DATE OF BIRTH        |  [QR code of
          PHONE         REGISTERED           |   patient ID]
          ADDRESS (two lines)                |
          Bring this card to every visit
    """
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=(CARD_W, CARD_H))
    c.setTitle(f"Patient ID card {patient_id}")
    pad = 4 * mm
    qr_size = 21 * mm
    qr_x = CARD_W - pad - qr_size
    text_w = qr_x - pad - 3 * mm
    col2 = pad + text_w / 2 + 1 * mm
    half = text_w / 2 - 1.5 * mm

    _card_header(c, hospital_name or "Welbody", "PATIENT ID CARD")

    # Name and number across the full width, the two things staff look for first.
    c.setFillColor(INK)
    name_size = _fit(c, full_name, "Helvetica-Bold", 12, CARD_W - 2 * pad)
    c.setFont("Helvetica-Bold", name_size)
    c.drawString(pad, CARD_H - 15.5 * mm, _ellipsize(c, full_name, "Helvetica-Bold", name_size, CARD_W - 2 * pad))
    c.setFillColor(BRAND)
    c.setFont("Courier-Bold", 9)
    c.drawString(pad, CARD_H - 19.8 * mm, patient_id)

    c.setStrokeColor(RULE)
    c.setLineWidth(0.4)
    c.line(pad, CARD_H - 21.8 * mm, CARD_W - pad, CARD_H - 21.8 * mm)

    y = CARD_H - 25 * mm
    _field(c, pad, y, "Gender", (gender or "").title() or "—", half)
    y2 = _field(c, col2, y, "Date of birth", date_of_birth or "—", half)
    y = y2
    _field(c, pad, y, "Phone", phone or "—", half)
    y = _field(c, col2, y, "Registered", _fmt_date(registered) if registered else "—", half)
    _field(c, pad, y, "Address", address or "—", text_w, value_size=6.5, lines=2)

    # QR of the patient number: any phone or 2D scanner reads it straight into a search box.
    qr_y = 6.5 * mm
    c.setFillColor(CARD_TINT)
    c.roundRect(qr_x - 1 * mm, qr_y - 1 * mm, qr_size + 2 * mm, qr_size + 2 * mm, 1.5 * mm, stroke=0, fill=1)
    _draw_qr(c, patient_id, qr_x, qr_y, qr_size)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 5)
    c.drawCentredString(qr_x + qr_size / 2, 3 * mm, "Patient number")
    c.setFont("Helvetica-Oblique", 5.5)
    c.drawString(pad, 3 * mm, "Bring this card to every visit")

    c.showPage()
    c.save()
    return buffer.getvalue()


# ── Staff ID cards ──────────────────────────────────────────────────────────
def _draw_qr(c: canvas.Canvas, value: str, x: float, y: float, size: float) -> None:
    widget = QrCodeWidget(value, barLevel="M")
    x1, y1, x2, y2 = widget.getBounds()
    w, h = x2 - x1, y2 - y1
    drawing = Drawing(size, size, transform=[size / w, 0, 0, size / h, 0, 0])
    drawing.add(widget)
    renderPDF.draw(drawing, c, x, y)


def _initials(name: str) -> str:
    parts = [p for p in name.replace(".", " ").split() if p]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def _draw_photo(c: canvas.Canvas, photo: Optional[bytes], name: str, x: float, y: float, w: float, h: float) -> None:
    c.setFillColor(CARD_TINT)
    c.setStrokeColor(RULE)
    c.setLineWidth(0.5)
    c.roundRect(x, y, w, h, 1.5 * mm, stroke=1, fill=1)
    if photo:
        try:
            c.saveState()
            clip = c.beginPath()
            clip.roundRect(x, y, w, h, 1.5 * mm)
            c.clipPath(clip, stroke=0, fill=0)
            c.drawImage(ImageReader(BytesIO(photo)), x, y, w, h, preserveAspectRatio=True, anchor="c", mask="auto")
            c.restoreState()
            return
        except Exception:  # a damaged image must not stop the whole sheet printing
            c.restoreState()
    c.setFillColor(BRAND)
    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(x + w / 2, y + h / 2 - 2.2 * mm, _initials(name))


def _draw_staff_card(c: canvas.Canvas, x: float, y: float, card: dict, hospital_name: str) -> None:
    """
        [ HOSPITAL NAME                         STAFF ID CARD ]
        +-------+  Full Name
        | photo |  Role · Department
        |       |  PHONE                    +---------+
        +-------+  ADDRESS (two lines)      |   QR    |
        Staff ID  USR-XXXX                  +---------+
        Issued    22 Dec 2026              Scan to sign in
    """
    pad = 3.5 * mm
    c.saveState()
    c.translate(x, y)
    c.setStrokeColor(RULE)
    c.setLineWidth(0.5)
    c.roundRect(0, 0, CARD_W, CARD_H, 3 * mm, stroke=1, fill=0)
    _card_header(c, hospital_name, "STAFF ID CARD")

    photo_w, photo_h = 19 * mm, 23.75 * mm  # 4:5, matches the stored photo
    photo_top = CARD_H - 12.5 * mm
    _draw_photo(c, card.get("photo"), card["name"], pad, photo_top - photo_h, photo_w, photo_h)

    qr_size = 21 * mm
    qr_x = CARD_W - pad - qr_size
    qr_y = 5 * mm
    tx = pad + photo_w + 3 * mm
    full_w = CARD_W - pad - tx           # beside the photo, above the QR code
    side_w = qr_x - tx - 2.5 * mm        # beside the photo, next to the QR code

    name = card["name"]
    c.setFillColor(INK)
    size = _fit(c, name, "Helvetica-Bold", 11, full_w)
    c.setFont("Helvetica-Bold", size)
    c.drawString(tx, CARD_H - 16 * mm, _ellipsize(c, name, "Helvetica-Bold", size, full_w))

    role = card["role"].replace("_", " ").title()
    if card.get("department"):
        role = f"{role}  ·  {card['department']}"
    c.setFillColor(BRAND)
    c.setFont("Helvetica-Bold", 7.5)
    c.drawString(tx, CARD_H - 20.2 * mm, _ellipsize(c, role, "Helvetica-Bold", 7.5, full_w))

    yy = CARD_H - 24.6 * mm
    yy = _field(c, tx, yy, "Phone", card.get("phone") or "—", side_w, value_size=7)
    _field(c, tx, yy, "Address", card.get("address") or "—", side_w, value_size=6.3, lines=2)

    c.setFillColor(MUTED)
    c.setFont("Helvetica", 5)
    c.drawString(pad, 8.6 * mm, "STAFF ID")
    c.drawString(pad, 4.6 * mm, "ISSUED")
    c.setFillColor(INK)
    c.setFont("Courier-Bold", 7)
    c.drawString(pad + 11 * mm, 8.6 * mm, card["user_id"])
    c.setFont("Helvetica-Bold", 6.5)
    c.drawString(pad + 11 * mm, 4.6 * mm, _fmt_date(card.get("issued_at")))

    _draw_qr(c, card["qr_value"], qr_x, qr_y, qr_size)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 5)
    c.drawCentredString(qr_x + qr_size / 2, 2.3 * mm, "Scan to sign in")
    c.restoreState()


def generate_staff_id_cards_pdf(hospital_name: str, cards: Iterable[dict]) -> bytes:
    """Cards laid out 2 x 5 on A4 with gaps for cutting. Each card dict:
    name, role, department, user_id, issued_at, qr_value, and optionally phone,
    address and photo (JPEG bytes)."""
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    c.setTitle(f"{hospital_name} staff ID cards")
    page_w, page_h = A4
    cols, rows = 2, 5
    gap = 6 * mm
    left = (page_w - cols * CARD_W - (cols - 1) * gap) / 2
    top = page_h - (page_h - rows * CARD_H - (rows - 1) * gap) / 2

    cards = list(cards)
    for i, card in enumerate(cards):
        slot = i % (cols * rows)
        if i and slot == 0:
            c.showPage()
        col, row = slot % cols, slot // cols
        x = left + col * (CARD_W + gap)
        y = top - (row + 1) * CARD_H - row * gap
        _draw_staff_card(c, x, y, card, hospital_name)
    if not cards:
        c.drawString(72, page_h - 72, "No cards.")
    c.showPage()
    c.save()
    return buffer.getvalue()


# ── Medication list ─────────────────────────────────────────────────────────
def generate_medication_list_pdf(patient_id: str, patient_name: Optional[str], medications: list[dict]) -> bytes:
    buffer = BytesIO()
    doc = canvas.Canvas(buffer, pagesize=(8.5 * inch, 11 * inch))

    y = 760
    doc.setFont("Helvetica-Bold", 14)
    doc.drawString(50, y, "WELBODY - MEDICATION LIST")
    y -= 25
    doc.setFont("Helvetica", 10)
    doc.drawString(50, y, f"Patient ID: {patient_id}")
    y -= 15
    doc.drawString(50, y, f"Patient Name: {patient_name or 'N/A'}")
    y -= 25

    if not medications:
        doc.drawString(50, y, "No medications prescribed.")
    else:
        for index, med in enumerate(medications, start=1):
            if y < 90:
                doc.showPage()
                y = 760
            doc.setFont("Helvetica-Bold", 10)
            doc.drawString(50, y, f"{index}. {med.get('medication_name', 'Unknown Medication')}")
            y -= 14
            doc.setFont("Helvetica", 9)
            doc.drawString(65, y, f"Dose: {med.get('dose') or 'N/A'}")
            y -= 12
            doc.drawString(65, y, f"Frequency: {med.get('frequency') or 'N/A'}")
            y -= 12
            doc.drawString(65, y, f"Duration: {med.get('duration') or 'N/A'}")
            y -= 12
            doc.drawString(65, y, f"Instructions: {med.get('instructions') or 'N/A'}")
            y -= 18

    doc.showPage()
    doc.save()
    buffer.seek(0)
    return buffer.getvalue()


# ── Patient medical report ──────────────────────────────────────────────────
def _enum(value) -> str:
    if value is None:
        return ""
    return str(getattr(value, "value", value)).replace("_", " ")


def generate_patient_report_pdf(
    hospital_name: str,
    patient,
    triage: Optional[dict],
    consultations: list,
    lab_results: list,
    lab_requests: list,
    prescriptions: list,
    assignments: list,
    generated_by: str,
) -> bytes:
    buffer = BytesIO()
    full_name = f"{patient.first_name} {patient.last_name or ''}".strip()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Medical report - {full_name}", author=generated_by,
    )
    base = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=base["Title"], fontSize=16, textColor=BRAND, alignment=0, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=base["Heading2"], fontSize=11.5, textColor=INK, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("body", parent=base["BodyText"], fontSize=9, leading=12, textColor=INK)
    small = ParagraphStyle("small", parent=body, fontSize=8, textColor=MUTED)
    cell = ParagraphStyle("cell", parent=body, fontSize=8, leading=10)

    def p(text, style=cell) -> Paragraph:
        return Paragraph(escape(str(text)) if text not in (None, "") else "-", style)

    def table(headers: list[str], rows: list[list], widths: list[float]) -> Table:
        data = [[Paragraph(f"<b>{escape(h)}</b>", cell) for h in headers]] + [[p(v) for v in r] for r in rows]
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
            ("LINEBELOW", (0, 0), (-1, 0), 0.6, RULE),
            ("LINEBELOW", (0, 1), (-1, -1), 0.3, RULE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        return t

    width = A4[0] - 36 * mm
    story = [
        Paragraph(escape(hospital_name), small),
        Paragraph("Patient Medical Report", h1),
        Paragraph(f"Generated {datetime.utcnow():%d %b %Y %H:%M} UTC by {escape(generated_by)}. Confidential.", small),
        Spacer(1, 6),
        Paragraph("Patient", h2),
        table(["Name", "Patient ID", "Gender", "Date of birth", "Phone"],
              [[full_name, patient.patient_id, patient.gender, patient.date_of_birth, patient.phone]],
              [width * 0.28, width * 0.22, width * 0.14, width * 0.18, width * 0.18]),
    ]
    if patient.allergies:
        story += [Spacer(1, 4), Paragraph(f"<b>Allergies:</b> {escape(patient.allergies)}", body)]
    if patient.address:
        story += [Paragraph(f"<b>Address:</b> {escape(patient.address)}", body)]

    if triage:
        vitals = triage.get("vital_signs") or {}
        vitals_text = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in vitals.items() if v) if isinstance(vitals, dict) else str(vitals)
        story += [Paragraph("Latest triage", h2), table(
            ["Date", "Priority", "Complaints", "Vital signs", "Notes"],
            [[_fmt_date(triage.get("created_at")), triage.get("priority"), triage.get("complaints"),
              vitals_text, triage.get("triage_notes")]],
            [width * 0.14, width * 0.12, width * 0.26, width * 0.28, width * 0.20])]

    story.append(Paragraph(f"Consultations ({len(consultations)})", h2))
    story.append(table(
        ["Date", "Doctor", "Complaint", "Diagnosis", "Treatment plan"],
        [[_fmt_date(c.consultation_date), c.doctor_name, c.chief_complaint, c.diagnosis, c.treatment_plan]
         for c in consultations] or [["No consultations recorded", "", "", "", ""]],
        [width * 0.13, width * 0.17, width * 0.22, width * 0.22, width * 0.26]))

    story.append(Paragraph(f"Laboratory results ({len(lab_results)})", h2))
    story.append(table(
        ["Date", "Test", "Result", "Flag", "Interpretation"],
        [[_fmt_date(r.completed_date or r.result_date), r.test_type,
          " ".join(str(x) for x in (r.result_numeric if r.result_numeric is not None else r.result_data, r.result_unit) if x not in (None, "")),
          r.abnormal_flag, r.interpretation] for r in lab_results] or [["No results", "", "", "", ""]],
        [width * 0.13, width * 0.25, width * 0.2, width * 0.12, width * 0.3]))

    pending = [r for r in lab_requests if _enum(r.status) not in ("completed", "cancelled")]
    if pending:
        story.append(Paragraph(f"Pending lab requests ({len(pending)})", h2))
        story.append(table(["Requested", "Test", "Priority", "Status"],
                           [[_fmt_date(r.requested_date), r.test_type, _enum(r.priority), _enum(r.status)] for r in pending],
                           [width * 0.2, width * 0.4, width * 0.2, width * 0.2]))

    story.append(Paragraph(f"Prescriptions ({len(prescriptions)})", h2))
    story.append(table(
        ["Date", "Medication", "Dose / route", "Frequency / duration", "Status"],
        [[_fmt_date(rx.prescribed_date), rx.medication_name, f"{rx.dose} {_enum(rx.route)}",
          f"{_enum(rx.frequency)} {rx.duration or ''}", _enum(rx.status)] for rx in prescriptions]
        or [["No prescriptions", "", "", "", ""]],
        [width * 0.13, width * 0.25, width * 0.2, width * 0.27, width * 0.15]))

    if assignments:
        story.append(Paragraph(f"Care team ({len(assignments)})", h2))
        story.append(table(["Assigned", "Staff", "Role", "Task", "Status"],
                           [[_fmt_date(a.assigned_date), a.staff_name, _enum(a.staff_role), a.task_description, _enum(a.status)]
                            for a in assignments],
                           [width * 0.13, width * 0.22, width * 0.12, width * 0.38, width * 0.15]))

    story += [Spacer(1, 16), Paragraph(f"Signature: ______________________   {escape(generated_by)}", body)]

    def footer(cv: canvas.Canvas, d) -> None:
        cv.saveState()
        cv.setFont("Helvetica", 7)
        cv.setFillColor(MUTED)
        cv.drawString(18 * mm, 9 * mm, f"{full_name} - {patient.patient_id}")
        cv.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Page {d.page}")
        cv.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
