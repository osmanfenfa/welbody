"""
Staff licences and training as PDF documents.

- `build_credentials_record`: one staff member's full record (licences, registrations,
  training, certificates) with the state of each, for the staff member or the admin.
- `build_credential_document`: one item on its own page. A course finished in Welbody
  becomes a certificate of completion issued by the hospital; anything issued elsewhere
  (a council licence, for example) becomes a "record on file" that says who issued it, so
  the document never claims the hospital issued someone else's licence.
"""
from datetime import datetime
from io import BytesIO
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.utils.report_pdf import (BRAND, INK, MARGIN, MUTED, RULE, S, WIDTH, P, _local, _NumberedCanvas, coloured,
                                  grid, section_title, table, when)

STATE_TEXT = {"Expired": "#dc2626", "Expires soon": "#b45309", "Valid": "#15803d", "No expiry": "#475569"}
ROLE_TEXT = {
    "ADMIN": "Administrator", "DOCTOR": "Doctor", "ATTENDING_DOCTOR": "Attending doctor", "NURSE": "Nurse",
    "TRIAGE": "Triage officer", "LAB_TECHNICIAN": "Laboratory technician", "PHARMACIST": "Pharmacist",
}

_center = {
    "c_title": ParagraphStyle("c_title", parent=S["title"], fontSize=24, leading=29, alignment=TA_CENTER),
    "c_sub": ParagraphStyle("c_sub", parent=S["body"], fontSize=10.5, leading=15, alignment=TA_CENTER, textColor=MUTED),
    "c_name": ParagraphStyle("c_name", parent=S["title"], fontSize=21, leading=26, alignment=TA_CENTER, textColor=BRAND),
    "c_item": ParagraphStyle("c_item", parent=S["title"], fontSize=15, leading=19, alignment=TA_CENTER),
    "c_hosp": ParagraphStyle("c_hosp", parent=S["hospital"], fontSize=12, leading=15, alignment=TA_CENTER),
}


def role_label(role: Optional[str]) -> str:
    return ROLE_TEXT.get((role or "").upper(), (role or "Staff").replace("_", " ").title())


def _header(hospital_name: str, hospital_address: Optional[str], title: str, meta: list[str]) -> Table:
    head = Table([[
        [P(escape(hospital_name), "hospital"),
         P(escape(hospital_address), "small") if hospital_address else P(""),
         Spacer(1, 3), P(escape(title), "title")],
        [P(escape(m), "meta") for m in meta],
    ]], colWidths=[WIDTH * 0.62, WIDTH * 0.38])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("LINEBELOW", (0, 0), (-1, 0), 1.2, BRAND),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return head


def _render(story: list, footer: str, title: str) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=14 * mm,
                            bottomMargin=18 * mm, title=title, author="Welbody")
    doc.build(story, canvasmaker=lambda *a, **k: _NumberedCanvas(*a, footer_left=footer, **k))
    return buf.getvalue()


def _state(c: dict) -> Paragraph:
    text = c["state"]
    if c.get("days_left") is not None and c["state"] in ("Expires soon", "Expired"):
        n = abs(c["days_left"])
        text += f" ({n} day{'s' if n != 1 else ''} {'left' if c['days_left'] >= 0 else 'ago'})"
    return P(coloured(text, STATE_TEXT.get(c["state"])))


def build_credentials_record(*, hospital_name: str, hospital_address: Optional[str], staff: dict,
                             credentials: list[dict], prepared_by: str) -> bytes:
    now = _local(datetime.utcnow())
    story: list = [_header(hospital_name, hospital_address, "Licences and Training Record",
                           [f"Staff ID {staff['user_id']}", f"Prepared {now:%d %B %Y, %H:%M}", f"By {prepared_by}"]),
                   Spacer(1, 8)]

    story += section_title("Staff member")
    story.append(grid([
        ("Name", staff.get("name")), ("Role", role_label(staff.get("role"))), ("Department", staff.get("department")),
        ("Staff ID", staff["user_id"]), ("Phone", staff.get("phone")), ("Email", staff.get("email")),
    ]))

    counts = {s: sum(1 for c in credentials if c["state"] == s) for s in STATE_TEXT}
    summary = " · ".join(coloured(f"{n} {s.lower()}", STATE_TEXT[s]) for s, n in counts.items() if n)
    story += section_title("Summary")
    story.append(P(f"{len(credentials)} item{'s' if len(credentials) != 1 else ''} on file"
                   + (f": {summary}" if summary else "."), "body"))

    for kind, heading in (("Licence", "Licences"), ("Registration", "Professional registrations"),
                          ("Training", "Training"), ("Certificate", "Certificates")):
        items = [c for c in credentials if c["kind"] == kind]
        if not items:
            continue
        story += section_title(f"{heading} ({len(items)})")
        story.append(table(
            ["Name", "Number", "Issued by", "Issued", "Expires", "Status"],
            [[P(f"<b>{escape(c['name'])}</b>" + (f"<br/><font color='#64748b'>{escape(c['notes'])}</font>"
                                                  if c.get("notes") else "")),
              c.get("number"), c.get("issuer"), when(c.get("issued_on")), when(c.get("expires_on")), _state(c)]
             for c in items],
            [0.27, 0.13, 0.18, 0.12, 0.12, 0.18]))

    if not credentials:
        story.append(Spacer(1, 6))
        story.append(P("No licences or training are on file yet. Ask the administrator to add them.", "small"))

    story += [Spacer(1, 14), P(
        "This record lists what the hospital holds on file. For a licence or registration, the issuing body "
        "remains the authority: confirm with it when in doubt.", "small")]
    return _render(story, f"{staff.get('name')} · {staff['user_id']} · Licences and training", "Licences and training")


def _qr(text: str, size: float = 30 * mm) -> Drawing:
    w = QrCodeWidget(text)
    x1, y1, x2, y2 = w.getBounds()
    d = Drawing(size, size, transform=[size / (x2 - x1), 0, 0, size / (y2 - y1), 0, 0])
    d.add(w)
    return d


def build_credential_document(*, hospital_name: str, hospital_address: Optional[str], staff: dict,
                              credential: dict, prepared_by: str, issued_here: bool,
                              certificate: Optional[dict] = None) -> bytes:
    """One credential on its own page (see the module note about `issued_here`).

    `certificate` (a course finished in Welbody): number, score, signatory, status and the
    address where anyone can check it, printed with a QR code."""
    now = _local(datetime.utcnow())
    c = credential
    story: list = [Spacer(1, 18 * mm), Paragraph(escape(hospital_name), _center["c_hosp"])]
    if hospital_address:
        story.append(Paragraph(escape(hospital_address), _center["c_sub"]))
    story.append(Spacer(1, 14 * mm))

    if issued_here:
        story += [Paragraph("Certificate of Completion", _center["c_title"]), Spacer(1, 8 * mm),
                  Paragraph("This is to certify that", _center["c_sub"]), Spacer(1, 3 * mm),
                  Paragraph(escape(staff.get("name") or ""), _center["c_name"]), Spacer(1, 2 * mm),
                  Paragraph(escape(role_label(staff.get("role"))), _center["c_sub"]), Spacer(1, 6 * mm),
                  Paragraph("has completed the training", _center["c_sub"]), Spacer(1, 3 * mm),
                  Paragraph(escape(c["name"]), _center["c_item"])]
    else:
        kind = c["kind"].lower()
        story += [Paragraph(f"{c['kind']} Record", _center["c_title"]), Spacer(1, 8 * mm),
                  Paragraph(f"The hospital holds the following {kind} on file for", _center["c_sub"]),
                  Spacer(1, 3 * mm), Paragraph(escape(staff.get("name") or ""), _center["c_name"]), Spacer(1, 2 * mm),
                  Paragraph(escape(role_label(staff.get("role"))), _center["c_sub"]), Spacer(1, 6 * mm),
                  Paragraph(escape(c["name"]), _center["c_item"])]

    cert = certificate or {}
    if cert.get("status") == "Revoked":
        story += [Spacer(1, 6 * mm), Paragraph("<font color='#dc2626'><b>REVOKED</b></font>", _center["c_item"]),
                  Paragraph(escape(cert.get("revoked_reason") or ""), _center["c_sub"])]
    story.append(Spacer(1, 12 * mm))
    details = [("Issued by", c.get("issuer") or (hospital_name if issued_here else None)),
               ("Certificate no." if cert else "Number", cert.get("number") or c.get("number")),
               ("Issued on", when(c.get("issued_on"))),
               ("Valid until", when(c.get("expires_on")) if c.get("expires_on") else "No expiry"),
               ("Status", P("Revoked", "value") if cert.get("status") == "Revoked" else _state(c)),
               ("Score", f"{cert['score']}%" if cert.get("score") is not None else None) if cert
               else ("Record no.", c["credential_id"])]
    story.append(grid(details, columns=3))

    story.append(Spacer(1, 22 * mm))
    signer = " · ".join(x for x in (cert.get("signatory_name"), cert.get("signatory_title")) if x)
    sign = Table([[P("Signature", "label"), P("Date", "label"), P("Hospital stamp", "label")],
                  [P(""), P(f"{now:%d %B %Y}", "value"), P("")],
                  [P(escape(signer), "small"), P(""), P("")]],
                 colWidths=[WIDTH * 0.4, WIDTH * 0.3, WIDTH * 0.3], rowHeights=[None, 16 * mm, None])
    sign.setStyle(TableStyle([("LINEBELOW", (0, 1), (0, 1), 0.6, INK), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LINEABOVE", (0, 0), (-1, 0), 0.4, RULE)]))
    story += [sign, Spacer(1, 10), P(f"Prepared by {escape(prepared_by)}.", "small")]
    if cert.get("verify_url"):
        check = Table([[_qr(cert["verify_url"]),
                        P(f"<b>Check this certificate</b><br/>Scan the code, or open<br/>{escape(cert['verify_url'])}", "small")]],
                      colWidths=[34 * mm, WIDTH - 34 * mm])
        check.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        story += [Spacer(1, 6), check]
    if not issued_here:
        story.append(P("The issuing body named above is the authority for this "
                       f"{c['kind'].lower()}: confirm with it when in doubt.", "small"))
    story.append(Spacer(1, 2))
    story.append(Paragraph(f"<font color='{MUTED.hexval().replace('0x', '#')}'>Staff ID {escape(staff['user_id'])}</font>",
                           S["small"]))
    return _render(story, f"{staff.get('name')} · {c['credential_id']}", c["name"])
