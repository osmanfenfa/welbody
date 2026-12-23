"""
The patient record beyond quick registration: sections (app/core/clinical_forms.py), visits,
documents, the triage suggestion, and the admin's non-clinical patient pages.
"""
from __future__ import annotations

import re
import secrets
from io import BytesIO
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core import clinical_forms as cf
from app.core.dependencies import (
    get_current_user, get_db, get_hospital_id, require_any_permission, require_permission,
)
from app.models.clinical_record import PatientDocument
from app.models.patient import Patient
from app.models.triage import Triage
from app.services import access_service, photo_service, record_service, staff_involvement, triage_scoring
from app.services.audit_service import AuditService
from app.utils.id_generator import generate_triage_id

router = APIRouter(prefix="/records", tags=["patient record"])
admin_router = APIRouter(prefix="/admin/patients", tags=["admin: patients"])

MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
DOCUMENT_TYPES = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


def _patient(db: Session, hospital_id: str, patient_id: str) -> Patient:
    patient = db.query(Patient).filter(Patient.patient_id == patient_id, Patient.hospital_id == hospital_id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    return patient


def _clinical_patient(db: Session, current_user: dict, hospital_id: str, patient_id: str) -> Patient:
    """A patient whose clinical record the caller may open (doctors: care team or emergency access)."""
    patient = _patient(db, hospital_id, patient_id)
    if record_service.may(current_user, [cf.READ]):
        access_service.require_access(db, current_user, patient)
    return patient


# ------------------------------------------------------------------ definitions and suggestion

@router.get("/forms")
def forms(current_user: dict = Depends(get_current_user)):
    """The record sections and their choices, for drawing the forms."""
    return {
        "sections": cf.public_definition(),
        "statuses": cf.ENCOUNTER_STATUSES,
        "open_statuses": cf.OPEN_STATUSES,
        "categories": [{"category": c, "colour": cf.TRIAGE_COLOURS[c], "acuity": cf.TRIAGE_ACUITY[c]}
                       for c in cf.TRIAGE_CATEGORIES],
        "danger_signs": [{"key": k, "label": label} for k, label in cf.DANGER_SIGNS],
        "document_types": cf.DOCUMENT_TYPES,
    }


class ScoreRequest(BaseModel):
    vitals: dict = Field(default_factory=dict)
    danger_signs: dict = Field(default_factory=dict)
    pregnancy: dict = Field(default_factory=dict)
    paediatric: dict = Field(default_factory=dict)
    age: Optional[float] = None
    age_unit: Optional[str] = None
    date_of_birth: Optional[str] = None


@router.post("/score")
def score(payload: ScoreRequest,
          current_user: dict = Depends(require_any_permission(cf.INTAKE, cf.CARE))):
    """Suggested triage category (SATS: TEWS + danger signs). Nothing is saved."""
    years = triage_scoring.age_in_years(payload.age, payload.age_unit, payload.date_of_birth)
    return triage_scoring.suggest(payload.vitals, payload.danger_signs, payload.pregnancy,
                                  payload.paediatric, years)


# ------------------------------------------------------------------ the record

@router.get("/patients/{patient_id}")
def get_record(patient_id: str, db: Session = Depends(get_db),
               current_user: dict = Depends(require_any_permission(cf.READ, cf.ADMIN_READ)),
               hospital_id: str = Depends(get_hospital_id)):
    clinical = record_service.may(current_user, [cf.READ])
    patient = _clinical_patient(db, current_user, hospital_id, patient_id)
    record = record_service.full_record(db, current_user, patient, clinical=clinical)
    if clinical:
        visits = {t.triage_id: t for t in db.query(Triage).filter(Triage.patient_id == patient_id)}
        for enc in record["encounters"]:
            if enc["status"] in cf.OPEN_STATUSES:
                enc["suggestion"] = record_service.suggestion_for(db, patient, visits[enc["encounter_id"]])
        record["document_count"] = db.query(PatientDocument).filter(PatientDocument.patient_id == patient_id).count()
    return record


def _audit(db, current_user, patient_id, action, section):
    AuditService.log_for_user(db, current_user, "PATIENT_RECORD_UPDATED", f"/records/patients/{patient_id}",
                              "PUT", f"{action} {section}", patient_id=patient_id)


@router.put("/patients/{patient_id}/sections/{section}")
def save_section(patient_id: str, section: str, data: dict = Body(...),
                 encounter_id: Optional[str] = Query(None),
                 db: Session = Depends(get_db),
                 current_user: dict = Depends(require_any_permission(cf.INTAKE, cf.CARE, cf.ADMIN_EDIT)),
                 hospital_id: str = Depends(get_hospital_id)):
    patient = _clinical_patient(db, current_user, hospital_id, patient_id)
    saved = record_service.save_form(db, current_user, patient, section, data, encounter_id)
    db.commit()
    _audit(db, current_user, patient_id, "Saved", section)
    return {"section": section, "data": saved}


@router.post("/patients/{patient_id}/sections/{section}/items", status_code=status.HTTP_201_CREATED)
def add_item(patient_id: str, section: str, data: dict = Body(...),
             encounter_id: Optional[str] = Query(None),
             db: Session = Depends(get_db),
             current_user: dict = Depends(require_any_permission(cf.INTAKE, cf.CARE)),
             hospital_id: str = Depends(get_hospital_id)):
    patient = _clinical_patient(db, current_user, hospital_id, patient_id)
    item = record_service.add_item(db, current_user, patient, section, data, encounter_id)
    db.commit()
    _audit(db, current_user, patient_id, "Added to", section)
    return item


@router.put("/patients/{patient_id}/sections/{section}/items/{item_id}")
def update_item(patient_id: str, section: str, item_id: str, data: dict = Body(...),
                encounter_id: Optional[str] = Query(None),
                db: Session = Depends(get_db),
                current_user: dict = Depends(require_any_permission(cf.INTAKE, cf.CARE)),
                hospital_id: str = Depends(get_hospital_id)):
    patient = _clinical_patient(db, current_user, hospital_id, patient_id)
    item = record_service.update_item(db, current_user, patient, section, item_id, data, encounter_id)
    db.commit()
    _audit(db, current_user, patient_id, "Changed an item in", section)
    return item


@router.delete("/patients/{patient_id}/sections/{section}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(patient_id: str, section: str, item_id: str,
                encounter_id: Optional[str] = Query(None),
                db: Session = Depends(get_db),
                current_user: dict = Depends(require_any_permission(cf.INTAKE, cf.CARE)),
                hospital_id: str = Depends(get_hospital_id)):
    patient = _clinical_patient(db, current_user, hospital_id, patient_id)
    record_service.delete_item(db, current_user, patient, section, item_id, encounter_id)
    db.commit()
    _audit(db, current_user, patient_id, "Removed an item from", section)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ visits

class NewVisit(BaseModel):
    visit_type: Optional[str] = None
    arrival_type: Optional[str] = None


@router.post("/patients/{patient_id}/visits", status_code=status.HTTP_201_CREATED)
def new_visit(patient_id: str, payload: NewVisit = Body(default_factory=NewVisit),
              db: Session = Depends(get_db),
              current_user: dict = Depends(require_permission(cf.INTAKE)),
              hospital_id: str = Depends(get_hospital_id)):
    """A returning patient arrives: open a new visit, waiting for triage."""
    patient = _patient(db, hospital_id, patient_id)
    visit_data = cf.clean(cf.section("visit"), {k: v for k, v in payload.model_dump().items() if v})
    triage_id = generate_triage_id(db)
    visit = Triage(triage_id=triage_id, patient_id=patient_id, hospital_id=hospital_id,
                   nurse_id=current_user.get("user_id"), nurse_name=record_service.staff_name(db, current_user),
                   encounter_number=record_service.encounter_number(triage_id), status="Awaiting Triage",
                   arrival_type=visit_data.get("arrival_type"))
    db.add(visit)
    db.flush()
    record_service.store_section(db, current_user, patient, visit, "visit", visit_data)
    patient.patient_type = "Returning Patient"
    db.commit()
    _audit(db, current_user, patient_id, "Opened a new visit", visit.encounter_number)
    return record_service.encounter_summary(visit)


class StatusChange(BaseModel):
    status: str


@router.put("/visits/{encounter_id}/status")
def change_status(encounter_id: str, payload: StatusChange, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_any_permission(cf.INTAKE, cf.CARE)),
                  hospital_id: str = Depends(get_hospital_id)):
    if payload.status not in cf.ENCOUNTER_STATUSES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Unknown status")
    visit = db.query(Triage).filter(Triage.triage_id == encounter_id, Triage.hospital_id == hospital_id).first()
    if not visit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found")
    _clinical_patient(db, current_user, hospital_id, visit.patient_id)
    visit.status = payload.status
    db.commit()
    _audit(db, current_user, visit.patient_id, f"Set status '{payload.status}' on", visit.encounter_number)
    return record_service.encounter_summary(visit)


# ------------------------------------------------------------------ documents

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._ -]+")


def _check_file(data: bytes) -> str:
    """The real type of an upload (not what the browser claims), or 400."""
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    try:
        with Image.open(BytesIO(data)) as img:
            fmt = img.format
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError):
        fmt = None
    mime = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}.get(fmt or "")
    if not mime:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload a PDF, JPEG, PNG or WebP file.")
    return mime


def _document_out(d: PatientDocument) -> dict:
    return {"document_id": d.document_id, "document_type": d.document_type, "description": d.description,
            "filename": d.filename, "content_type": d.content_type, "size": d.size,
            "encounter_id": d.encounter_id, "uploaded_by": d.uploaded_by_name, "created_at": d.created_at}


@router.get("/patients/{patient_id}/documents")
def list_documents(patient_id: str, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission(cf.READ)),
                   hospital_id: str = Depends(get_hospital_id)):
    _clinical_patient(db, current_user, hospital_id, patient_id)
    docs = (db.query(PatientDocument).filter(PatientDocument.patient_id == patient_id)
            .order_by(PatientDocument.created_at.desc(), PatientDocument.id.desc()).all())
    return {"documents": [_document_out(d) for d in docs]}


@router.post("/patients/{patient_id}/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(patient_id: str, request: Request,
                          document_type: str = Query(...),
                          filename: str = Query("document", max_length=200),
                          description: Optional[str] = Query(None, max_length=1000),
                          encounter_id: Optional[str] = Query(None),
                          db: Session = Depends(get_db),
                          current_user: dict = Depends(require_permission("record.document.manage")),
                          hospital_id: str = Depends(get_hospital_id)):
    """The file is the request body (like staff photos); its details are query parameters."""
    patient = _clinical_patient(db, current_user, hospital_id, patient_id)
    if document_type not in cf.DOCUMENT_TYPES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Choose a document type")
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_DOCUMENT_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="The file is larger than 10 MB.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_DOCUMENT_BYTES:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="The file is larger than 10 MB.")
    data = bytes(body)
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The file is empty.")
    if document_type == "Patient Photograph":
        data = await run_in_threadpool(photo_service.normalise, data)  # no EXIF/GPS, fixed rotation, passport crop
        mime = "image/jpeg"
    else:
        mime = await run_in_threadpool(_check_file, data)
    if encounter_id and not db.query(Triage).filter(Triage.triage_id == encounter_id,
                                                     Triage.patient_id == patient_id).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visit not found")
    name = re.split(r"[\\/]", filename)[-1]  # never a path
    base = _SAFE_NAME.sub("_", name.rsplit(".", 1)[0]).strip(". ")[:80] or "document"
    doc = PatientDocument(
        document_id=f"DOC-{secrets.token_hex(6).upper()}", hospital_id=hospital_id, patient_id=patient.patient_id,
        encounter_id=encounter_id or None, document_type=document_type,
        description=(description or "").strip() or None,
        filename=f"{base}.{DOCUMENT_TYPES[mime]}", content_type=mime, size=len(data), content=data,
        uploaded_by_id=current_user.get("user_id"), uploaded_by_name=record_service.staff_name(db, current_user),
        uploaded_by_role=current_user.get("role"),
    )
    db.add(doc)
    db.commit()
    _audit(db, current_user, patient_id, "Uploaded", document_type)
    return _document_out(doc)


@router.get("/documents/{document_id}")
def download_document(document_id: str, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_permission(cf.READ)),
                      hospital_id: str = Depends(get_hospital_id)):
    doc = db.query(PatientDocument).filter(PatientDocument.document_id == document_id,
                                           PatientDocument.hospital_id == hospital_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    _clinical_patient(db, current_user, hospital_id, doc.patient_id)
    AuditService.log_for_user(db, current_user, "PATIENT_DOCUMENT_OPENED", f"/records/documents/{document_id}",
                              "GET", f"Opened {doc.document_type}", patient_id=doc.patient_id)
    return Response(content=doc.content, media_type=doc.content_type,
                    headers={"Content-Disposition": f'inline; filename="{doc.filename}"',
                             "Cache-Control": "no-store"})


@router.get("/patients/{patient_id}/photo")
def patient_photo(patient_id: str, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_any_permission(cf.READ, cf.ADMIN_READ)),
                  hospital_id: str = Depends(get_hospital_id)):
    _clinical_patient(db, current_user, hospital_id, patient_id)
    doc = (db.query(PatientDocument)
           .filter(PatientDocument.patient_id == patient_id, PatientDocument.document_type == "Patient Photograph")
           .order_by(PatientDocument.created_at.desc(), PatientDocument.id.desc()).first())
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No photo")
    return Response(content=doc.content, media_type=doc.content_type, headers={"Cache-Control": "no-store"})


# ------------------------------------------------------------------ admin: non-clinical patient pages

@admin_router.get("")
def admin_list_patients(q: Optional[str] = None, skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
                        db: Session = Depends(get_db),
                        current_user: dict = Depends(require_permission(cf.ADMIN_READ)),
                        hospital_id: str = Depends(get_hospital_id)):
    query = db.query(Patient).filter(Patient.hospital_id == hospital_id)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(or_(Patient.patient_id.ilike(pattern), Patient.first_name.ilike(pattern),
                                 Patient.last_name.ilike(pattern), Patient.phone.ilike(pattern),
                                 Patient.hospital_number.ilike(pattern), Patient.card_number.ilike(pattern)))
    total = query.count()
    rows = query.order_by(Patient.created_at.desc(), Patient.id.desc()).offset(skip).limit(limit).all()
    out = []
    for p in rows:
        latest = (db.query(Triage).filter(Triage.patient_id == p.patient_id)
                  .order_by(Triage.created_at.desc(), Triage.id.desc()).first())
        item = record_service.patient_header(p)
        item["last_visit"] = ({"encounter_number": latest.encounter_number, "status": latest.status,
                               "created_at": latest.created_at} if latest else None)
        out.append(item)
    return {"total": total, "patients": out}


@admin_router.get("/{patient_id}")
def admin_patient(patient_id: str, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission(cf.ADMIN_READ)),
                  hospital_id: str = Depends(get_hospital_id)):
    """Identity, contacts, payment, visits (dates and status only) and every member of staff
    involved. No clinical content."""
    patient = _patient(db, hospital_id, patient_id)
    record = record_service.full_record(db, current_user, patient, clinical=False)
    for enc in record["encounters"]:
        for key in ("category", "colour", "acuity", "tews"):
            enc.pop(key, None)
    record["staff"] = staff_involvement.involvement(db, patient)
    return record
