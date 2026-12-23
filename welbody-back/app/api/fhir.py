"""HL7 FHIR R4 read API (app/services/fhir_service.py). Responses are application/fhir+json.
Doctors export only patients they may open (care team or emergency access); every export
is audit-logged with the patient."""
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.models.hospital import Hospital
from app.models.patient import Patient
from app.services import access_service, fhir_service, monitor_service
from app.services.audit_service import AuditService

router = APIRouter(prefix="/fhir", tags=["fhir"])
FHIR_JSON = "application/fhir+json"


def _fhir(body: dict, code: int = 200) -> Response:
    return Response(content=json.dumps(body, default=str), media_type=FHIR_JSON, status_code=code)


def _patient(db: Session, patient_id: str, hospital_id: str, current_user: dict) -> Patient:
    p = db.query(Patient).filter(Patient.patient_id == patient_id, Patient.hospital_id == hospital_id).first()
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    access_service.require_access(db, current_user, p)
    return p


@router.get("/metadata")
def metadata(current_user: dict = Depends(require_permission("fhir.export"))):
    return _fhir(fhir_service.capability_statement())


@router.get("/Patient")
def search_patients(
    identifier: Optional[str] = None,
    name: Optional[str] = None,
    count: int = Query(20, alias="_count", ge=1, le=100),
    offset: int = Query(0, alias="_offset", ge=0),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("fhir.export")),
    hospital_id: str = Depends(get_hospital_id),
):
    q = db.query(Patient).filter(Patient.hospital_id == hospital_id)
    if access_service.restricted(current_user):
        q = q.filter(access_service.accessible_condition(current_user["user_id"]))
    if identifier:
        q = q.filter(Patient.patient_id == identifier.split("|")[-1].strip())
    if name:
        pattern = f"%{name.strip()}%"
        q = q.filter(or_(Patient.first_name.ilike(pattern), Patient.last_name.ilike(pattern)))
    total = q.count()
    hospital = db.query(Hospital).filter(Hospital.hospital_id == hospital_id).first()
    rows = q.order_by(Patient.id).offset(offset).limit(count).all()
    return _fhir(fhir_service.bundle("searchset", [fhir_service.patient_resource(p, hospital) for p in rows], total))


@router.get("/Patient/{patient_id}")
def read_patient(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("fhir.export")),
    hospital_id: str = Depends(get_hospital_id),
):
    p = _patient(db, patient_id, hospital_id, current_user)
    hospital = db.query(Hospital).filter(Hospital.hospital_id == hospital_id).first()
    return _fhir(fhir_service.patient_resource(p, hospital))


@router.get("/Patient/{patient_id}/$everything")
def patient_everything(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("fhir.export")),
    hospital_id: str = Depends(get_hospital_id),
):
    p = _patient(db, patient_id, hospital_id, current_user)
    body = fhir_service.everything(db, p)
    AuditService.log_for_user(db, current_user, "FHIR_EXPORT", f"/fhir/Patient/{patient_id}/$everything", "GET",
                              f"{len(body['entry'])} resources", patient_id=patient_id)
    monitor_service.data_export(hospital_id, current_user["user_id"], current_user["username"], f"FHIR {patient_id}")
    return Response(content=json.dumps(body, default=str), media_type=FHIR_JSON,
                    headers={"Content-Disposition": f'attachment; filename="{patient_id}-fhir.json"'})
