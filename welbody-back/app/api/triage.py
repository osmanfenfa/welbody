import json
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.models.hospital import Hospital
from app.models.patient import Patient
from app.models.triage import Triage
from app.models.user import User
from app.schemas.triage import (
    PatientListResponse,
    PatientRecordResponse,
    PatientRegistrationRequest,
    PatientRegistrationResponse,
    PatientUpdateRequest,
    TriageDataResponse,
    PatientDemography,
)
from app.core import clinical_forms as cf
from app.services import access_service, idempotency, record_service, triage_scoring
from app.utils.id_generator import generate_patient_id, generate_triage_id
from app.utils.pdf_generator import generate_patient_id_card_pdf

router = APIRouter(prefix="/triage", tags=["triage"])

def _serialize_vital_signs(vital_signs: Optional[dict]) -> Optional[str]:
    if vital_signs is None:
        return None
    return json.dumps(vital_signs)

def _parse_vital_signs(raw: Optional[str]) -> Optional[dict]:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    except Exception:
        return {"value": raw}

def _serialize_assessment(complaints: Optional[str], triage_notes: Optional[str]) -> Optional[str]:
    payload = {}
    if complaints is not None:
        payload["complaints"] = complaints
    if triage_notes is not None:
        payload["triage_notes"] = triage_notes
    if not payload:
        return None
    return json.dumps(payload)

def _parse_assessment(raw: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    if not raw:
        return None, None
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed.get("complaints"), parsed.get("triage_notes")
    except Exception:
        pass
    return None, raw

def _resolve_officer_name(db: Session, current_user: dict, requested_name: Optional[str]) -> Optional[str]:
    if requested_name:
        return requested_name
    user_id = current_user.get("user_id")
    if not user_id:
        return None
    db_user = db.query(User).filter(User.user_id == user_id).first()
    if not db_user:
        return None
    return db_user.full_name or db_user.username

def _latest_triage(db: Session, patient_id: str) -> Optional[Triage]:
    return (
        db.query(Triage)
        .filter(Triage.patient_id == patient_id)
        .order_by(Triage.created_at.desc(), Triage.id.desc())
        .first()
    )

def _triage_to_response(record: Optional[Triage]) -> Optional[TriageDataResponse]:
    if not record:
        return None
    complaints, triage_notes = _parse_assessment(record.assessment_notes)
    return TriageDataResponse(
        triage_id=record.triage_id,
        encounter_number=record.encounter_number,
        status=record.status,
        category=record.category,
        colour=cf.triage_colour(record.category),
        acuity=record.acuity,
        tews=record.tews_score,
        nurse_name=record.nurse_name,
        priority=record.priority,
        complaints=complaints,
        vital_signs=_parse_vital_signs(record.vital_signs),
        triage_notes=triage_notes,
        created_at=record.created_at,
    )

def _patient_to_response(patient: Patient, latest: Optional[Triage]) -> PatientRecordResponse:
    return PatientRecordResponse(
        patient_id=patient.patient_id,
        first_name=patient.first_name,
        middle_name=patient.middle_name,
        last_name=patient.last_name,
        age=patient.age,
        age_unit=patient.age_unit,
        identification_status=patient.identification_status,
        hospital_number=patient.hospital_number,
        date_of_birth=patient.date_of_birth,
        gender=record_service.display_sex(patient.gender),
        phone=patient.phone,
        address=patient.address,
        allergies=patient.allergies,
        patient_notes=patient.notes,
        created_at=patient.created_at,
        updated_at=patient.updated_at,
        latest_triage=_triage_to_response(latest),
    )

def _patient_to_demography(patient: Patient, latest: Optional[Triage]) -> PatientDemography:
    return PatientDemography(
        patient_id=patient.patient_id,
        first_name=patient.first_name,
        last_name=patient.last_name,
        gender=patient.gender,
        phone=patient.phone,
        address=patient.address,
        patient_notes=patient.notes,
        created_at=patient.created_at,
        updated_at=patient.updated_at,
        latest_triage=_triage_to_response(latest),
    )

@router.post("/patients/register", response_model=PatientRegistrationResponse, status_code=status.HTTP_201_CREATED)
def register_patient(
    payload: PatientRegistrationRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("patient.create")),
    hospital_id: str = Depends(get_hospital_id),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
):
    """Register a patient with their first triage. Send an Idempotency-Key when the request
    may be retried (offline sync): a repeat returns the first reply instead of a duplicate."""
    replayed = idempotency.replay(db, current_user, idempotency_key, "/triage/patients/register")
    if replayed:
        return replayed
    unidentified = payload.identification_status == "Unidentified"
    first_name = (payload.first_name or "").strip()
    if not first_name and not unidentified:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail="Enter the first name, or register the patient as unidentified")
    ident = cf.clean(cf.section("identification"), {
        k: v for k, v in {
            "identification_status": "Unidentified" if unidentified else "Identified",
            "age": payload.age, "age_unit": payload.age_unit or ("Years" if payload.age is not None else None),
            "sex": record_service.display_sex(payload.sex or payload.gender),
        }.items() if v not in (None, "")
    })
    vitals = cf.clean(cf.section("vitals"), payload.vitals or {})
    danger = cf.clean(cf.section("danger_signs"), payload.danger_signs or {})
    visit_answers = cf.clean(cf.section("visit"), {k: v for k, v in {
        "arrival_type": payload.arrival_type, "visit_type": payload.visit_type}.items() if v})
    legacy = {"emergency": "Emergency", "urgent": "Urgent", "routine": "Non-Urgent"}
    category = payload.category or legacy.get((payload.priority or "").lower())
    if category and category not in cf.TRIAGE_CATEGORIES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Unknown triage category")
    years = triage_scoring.age_in_years(ident.get("age"), ident.get("age_unit"), payload.date_of_birth)
    suggestion = triage_scoring.suggest(vitals, danger, age_years=years)
    complaint = payload.complaints

    officer = _resolve_officer_name(db, current_user, payload.officer_name)
    patient = Patient(
        patient_id=generate_patient_id(db),
        first_name=first_name or "Unidentified",
        middle_name=(payload.middle_name or "").strip() or None,
        last_name=(payload.last_name or "").strip() or None,
        date_of_birth=payload.date_of_birth,
        gender=ident.get("sex"),
        age=ident.get("age"),
        age_unit=ident.get("age_unit"),
        identification_status=ident["identification_status"],
        patient_type="New Patient",
        phone=payload.phone,
        address=payload.address,
        allergies=payload.allergies,
        notes=payload.patient_notes or payload.notes,
        hospital_id=hospital_id,
        registered_by_id=current_user.get("user_id"),
        registered_by_name=record_service.staff_name(db, current_user),
    )
    triage_id = generate_triage_id(db)
    started = bool(vitals or danger or complaint or payload.vital_signs)
    triage_record = Triage(
        triage_id=triage_id,
        patient_id=patient.patient_id,
        hospital_id=hospital_id,
        nurse_id=current_user.get("user_id"),
        nurse_name=officer,
        priority=payload.priority,
        vital_signs=_serialize_vital_signs(payload.vital_signs),
        assessment_notes=_serialize_assessment(complaint, payload.triage_notes),
        encounter_number=record_service.encounter_number(triage_id),
        status="Awaiting Consultation" if category else "Triage in Progress" if started else "Awaiting Triage",
        arrival_type=visit_answers.get("arrival_type"),
        tews_score=suggestion["tews"],
    )
    record_service.set_category(triage_record, category, suggestion["tews"])
    try:
        db.add(patient)
        db.add(triage_record)
        db.flush()
        now = datetime.utcnow()
        visit_answers.setdefault("arrival_date", now.strftime("%Y-%m-%d"))
        visit_answers.setdefault("arrival_time", now.strftime("%H:%M"))
        record_service.store_section(db, current_user, patient, triage_record, "visit", visit_answers)
        if vitals:
            record_service.store_section(db, current_user, patient, triage_record, "vitals", vitals)
            record_service.mirror_visit(db, patient, triage_record, "vitals", vitals)
        record_service.store_section(db, current_user, patient, triage_record, "danger_signs", danger)
        if complaint:
            record_service.store_section(db, current_user, patient, triage_record, "assessment",
                                         {"assessment_type": "Initial Assessment", "presenting_complaint": complaint})
        if category:
            classification = {"scale": "SATS", "category": category}
            if suggestion["tews"] is not None:
                classification["score"] = suggestion["tews"]
            reason = (payload.classification_reason or "").strip()
            if not reason and suggestion["reasons"]:
                reason = "; ".join(suggestion["reasons"])[:4000]
            if reason:
                classification["reason"] = reason
            record_service.store_section(db, current_user, patient, triage_record, "classification",
                                         cf.clean(cf.section("classification"), classification))
        db.commit()
        db.refresh(patient)
        db.refresh(triage_record)
    except Exception:
        db.rollback()
        raise  # logged with a request id and returned as a generic 500 by the middleware

    response = _patient_to_response(patient, triage_record).model_dump()
    response["id_card_url"] = f"/triage/patients/{patient.patient_id}/id-card"
    response["suggestion"] = suggestion
    idempotency.save(db, current_user, idempotency_key, "/triage/patients/register", 201,
                     PatientRegistrationResponse.model_validate(response).model_dump(mode="json"))
    return response

@router.get("/patients", response_model=PatientListResponse)
def list_patients(
    q: Optional[str] = None,
    visit_status: Optional[str] = Query(None, description="Only patients whose latest visit has this status; 'open' for any open one"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("patient.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    query = db.query(Patient).filter(Patient.hospital_id == hospital_id)
    if access_service.restricted(current_user):  # doctors: same care-team rule as /doctor/patients
        query = query.filter(access_service.accessible_condition(current_user["user_id"]))
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Patient.patient_id.ilike(pattern),
                Patient.first_name.ilike(pattern),
                Patient.last_name.ilike(pattern),
                Patient.phone.ilike(pattern),
                Patient.hospital_number.ilike(pattern),
                Patient.card_number.ilike(pattern),
            )
        )
    if visit_status:
        latest = (db.query(Triage.patient_id, func.max(Triage.id).label("last_id"))
                  .group_by(Triage.patient_id).subquery())
        wanted = cf.OPEN_STATUSES if visit_status == "open" else [visit_status]
        query = (query.join(latest, latest.c.patient_id == Patient.patient_id)
                 .join(Triage, Triage.id == latest.c.last_id)
                 .filter(Triage.status.in_(wanted)))
        total = query.count()
        records = (query.order_by(Triage.acuity.is_(None), Triage.acuity, Triage.created_at)
                   .offset(skip).limit(max(1, min(limit, 200))).all())
        patients = [_patient_to_response(record, _latest_triage(db, record.patient_id)) for record in records]
        return {"total": total, "patients": patients}
    total = query.count()
    records = query.order_by(Patient.updated_at.desc()).offset(max(skip, 0)).limit(max(1, min(limit, 200))).all()
    patients = [_patient_to_response(record, _latest_triage(db, record.patient_id)) for record in records]
    return {"total": total, "patients": patients}

@router.get("/patients/{patient_id}", response_model=PatientRecordResponse)
def get_patient(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("patient.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    patient = db.query(Patient).filter(Patient.patient_id == patient_id, Patient.hospital_id == hospital_id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    access_service.require_access(db, current_user, patient)
    return _patient_to_response(patient, _latest_triage(db, patient_id))

@router.put("/patients/{patient_id}", response_model=PatientRecordResponse)
def update_patient(
    patient_id: str,
    payload: PatientUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("patient.update")),
    hospital_id: str = Depends(get_hospital_id),
):
    patient = db.query(Patient).filter(Patient.patient_id == patient_id, Patient.hospital_id == hospital_id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    data = payload.model_dump(exclude_unset=True)
    for field_name, value in data.items():
        if field_name in {"patient_notes"}:
            patient.notes = value
        elif hasattr(patient, field_name) and field_name not in {"complaints", "vital_signs", "triage_notes", "priority", "officer_name"}:
            setattr(patient, field_name, value)

    should_add_triage = any(
        data.get(field) is not None for field in ["complaints", "vital_signs", "triage_notes", "priority", "officer_name"]
    )
    new_triage_record = None
    if should_add_triage:
        new_id = generate_triage_id(db)
        legacy = {"emergency": "Emergency", "urgent": "Urgent", "routine": "Non-Urgent"}
        new_triage_record = Triage(
            triage_id=new_id,
            encounter_number=record_service.encounter_number(new_id),
            status="Awaiting Consultation" if data.get("priority") else "Triage in Progress",
            nurse_id=current_user.get("user_id"),
            patient_id=patient.patient_id,
            hospital_id=hospital_id,
            nurse_name=_resolve_officer_name(db, current_user, data.get("officer_name")),
            priority=data.get("priority"),
            vital_signs=_serialize_vital_signs(data.get("vital_signs")),
            assessment_notes=_serialize_assessment(data.get("complaints"), data.get("triage_notes")),
        )
        record_service.set_category(new_triage_record, legacy.get((data.get("priority") or "").lower()))
        db.add(new_triage_record)

    try:
        db.commit()
        db.refresh(patient)
        if new_triage_record is not None:
            db.refresh(new_triage_record)
    except Exception:
        db.rollback()
        raise  # logged with a request id and returned as a generic 500 by the middleware

    latest = new_triage_record or _latest_triage(db, patient.patient_id)
    return _patient_to_response(patient, latest)

@router.get("/patients/{patient_id}/id-card")
def print_patient_card(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("patient.card.print")),
    hospital_id: str = Depends(get_hospital_id),
):
    patient = db.query(Patient).filter(Patient.patient_id == patient_id, Patient.hospital_id == hospital_id).first()
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    hospital = db.query(Hospital).filter(Hospital.hospital_id == hospital_id).first()
    full_name = f"{patient.first_name} {patient.last_name or ''}".strip()
    pdf_data = generate_patient_id_card_pdf(
        patient_id=patient.patient_id,
        full_name=full_name,
        gender=patient.gender,
        date_of_birth=patient.date_of_birth,
        hospital_name=hospital.name if hospital else None,
        phone=patient.phone,
        registered=patient.created_at,
        address=patient.address,
    )
    return Response(
        content=pdf_data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{patient.patient_id}-id-card.pdf"'},
    )