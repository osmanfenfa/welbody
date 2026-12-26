from datetime import datetime
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.models.patient import Patient
from app.models.drug import Drug
from app.models.prescription import Prescription, PrescriptionStatus
from app.schemas.pharmacy import (
    AvailabilityUpdateRequest,
    DrugCreate,
    DrugResponse,
    DrugUpdate,
    StockUpdateRequest,
)
from app.services.audit_service import AuditService
from app.services import drug_import_service, idempotency, record_service
from app.services.pharmacy_service import PharmacyService, StockError
from app.utils.pdf_generator import generate_medication_list_pdf

router = APIRouter(prefix="/pharmacy", tags=["pharmacy"])


def _drug_or_404(drug):
    if not drug:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drug not found")
    return drug


def _stock_error(exc: StockError) -> HTTPException:
    detail = exc.message if exc.available is None else f"{exc.message} (available: {exc.available})"
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


@router.get("/drugs", response_model=List[DrugResponse])
def list_drugs(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.read")),
    hid: str = Depends(get_hospital_id),
):
    return PharmacyService.list_drugs(db, hid, skip=skip, limit=min(limit, 500))


@router.post("/drugs", response_model=DrugResponse, status_code=status.HTTP_201_CREATED)
def create_drug(
    drug: DrugCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.manage")),
    hid: str = Depends(get_hospital_id),
):
    created = PharmacyService.create_drug(db, hid, drug)
    AuditService.log_for_user(db, current_user, "INVENTORY_DRUG_CREATED", "/pharmacy/drugs", "POST", f"Created drug {created.drug_id}")
    return created


# ── Bulk upload ─────────────────────────────────────────────────────────────
@router.get("/drug-import/template")
def drug_import_template(
    format: Literal["xlsx", "csv"] = "xlsx",
    current_user: dict = Depends(require_permission("inventory.drug.manage")),
):
    data = drug_import_service.template(format)
    media = "text/csv; charset=utf-8" if format == "csv" else \
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(content=data, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="medicines-template.{format}"'})


@router.post("/drug-import")
async def drug_import(
    request: Request,
    mode: Literal["add", "replace"] = "add",
    dry_run: bool = True,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.manage")),
    hid: str = Depends(get_hospital_id),
):
    """Upload medicines from an .xlsx or .csv file sent as the raw request body.

    dry_run=true (default) only checks the file and reports what each row would do.
    dry_run=false saves the valid rows; rows with errors are skipped.
    mode=add adds the file's quantity to an existing medicine's stock; mode=replace sets it.
    """
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > drug_import_service.MAX_BYTES:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="The file is larger than 5 MB.")
    analysis = await run_in_threadpool(drug_import_service.analyse, db, hid, bytes(body), mode)
    result = drug_import_service.public(analysis)
    if not dry_run:
        if analysis["summary"]["create"] + analysis["summary"]["update"] == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No valid rows to import.")
        result["imported"] = await run_in_threadpool(drug_import_service.apply, db, hid, analysis)
        AuditService.log_for_user(
            db, current_user, "INVENTORY_DRUG_IMPORT", "/pharmacy/drug-import", "POST",
            f"Bulk upload ({mode}): {result['imported']['created']} added, "
            f"{result['imported']['updated']} updated, {result['imported']['skipped']} skipped",
        )
    return result


@router.get("/drugs/{drug_id}", response_model=DrugResponse)
def get_drug(
    drug_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.read")),
    hid: str = Depends(get_hospital_id),
):
    return _drug_or_404(PharmacyService.get_drug(db, hid, drug_id))


@router.put("/drugs/{drug_id}", response_model=DrugResponse)
def update_drug(
    drug_id: str,
    data: DrugUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.manage")),
    hid: str = Depends(get_hospital_id),
):
    return _drug_or_404(PharmacyService.update_drug(db, hid, drug_id, data))


@router.put("/drugs/{drug_id}/stock", response_model=DrugResponse)
def update_stock(
    drug_id: str,
    req: StockUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.update_stock")),
    hid: str = Depends(get_hospital_id),
):
    try:
        drug = PharmacyService.update_stock(db, hid, drug_id, req.quantity, operation=req.operation)
    except StockError as exc:
        raise _stock_error(exc) from None
    _drug_or_404(drug)
    AuditService.log_for_user(db, current_user, "INVENTORY_DRUG_STOCK_UPDATED", f"/pharmacy/drugs/{drug_id}/stock", "PUT",
                              f"Stock {req.operation} {req.quantity} for {drug_id}")
    return drug


@router.put("/drugs/{drug_id}/availability", response_model=DrugResponse)
def update_availability(
    drug_id: str,
    req: AvailabilityUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.update_stock")),
    hid: str = Depends(get_hospital_id),
):
    return _drug_or_404(PharmacyService.update_availability(db, hid, drug_id, req.is_available))


@router.get("/formulary")
def formulary(
    q: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("formulary.read")),
    hid: str = Depends(get_hospital_id),
):
    """Drug names for the doctor's prescription form, so prescriptions match what the pharmacy stocks."""
    query = db.query(Drug).filter(Drug.hospital_id == hid)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(or_(Drug.name.ilike(pattern), Drug.generic_name.ilike(pattern)))
    return {"drugs": [
        {"name": d.name, "generic_name": d.generic_name, "strength": d.strength, "formulation": d.formulation,
         "in_stock": (d.quantity_in_stock or 0) > 0 and d.is_available}
        for d in query.order_by(Drug.name).limit(500)
    ]}


@router.get("/prescriptions")
def prescription_queue(
    status_filter: Literal["pending", "dispensed", "all"] = Query("pending", alias="status"),
    q: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("prescription.queue.read")),
    hid: str = Depends(get_hospital_id),
):
    """Every prescription doctors have issued in this hospital: the pharmacist's work queue."""
    query = db.query(Prescription).options(joinedload(Prescription.patient)).filter(Prescription.hospital_id == hid)
    if status_filter == "pending":
        query = query.filter(Prescription.status.in_([PrescriptionStatus.ISSUED, PrescriptionStatus.DRAFT]))
    elif status_filter == "dispensed":
        query = query.filter(Prescription.status.in_([PrescriptionStatus.DISPENSED, PrescriptionStatus.COMPLETED]))
    if q:
        pattern = f"%{q.strip()}%"
        query = query.join(Patient, Patient.patient_id == Prescription.patient_id).filter(or_(
            Prescription.patient_id.ilike(pattern), Prescription.prescription_id.ilike(pattern),
            Prescription.medication_name.ilike(pattern), Patient.first_name.ilike(pattern), Patient.last_name.ilike(pattern),
        ))
    total = query.count()
    # Pending work oldest first (first come, first served); history newest first.
    order = (Prescription.prescribed_date.asc(), Prescription.id.asc()) if status_filter == "pending" \
        else (Prescription.prescribed_date.desc(), Prescription.id.desc())
    rows = query.order_by(*order).offset(skip).limit(limit).all()

    stock = {name: qty for name, qty in db.query(func.lower(Drug.name), Drug.quantity_in_stock).filter(Drug.hospital_id == hid)}
    return {
        "total": total,
        "prescriptions": [
            {
                "prescription_id": m.prescription_id,
                "patient_id": m.patient_id,
                "patient_name": f"{m.patient.first_name} {m.patient.last_name or ''}".strip() if m.patient else None,
                "allergies": m.patient.allergies if m.patient else None,
                "medication_name": m.medication_name,
                "dose": m.dose,
                "route": m.route,
                "frequency": m.frequency,
                "duration": m.duration,
                "total_quantity": m.total_quantity,
                "instructions": m.special_instructions or m.instructions,
                "clinical_indication": m.clinical_indication,
                "doctor_name": m.doctor_name,
                "status": m.status,
                "prescribed_date": m.prescribed_date,
                "dispensed_date": m.dispensed_date,
                "in_stock": stock.get((m.medication_name or "").lower()),
            }
            for m in rows
        ],
    }


@router.get("/summary")
def pharmacy_summary(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("prescription.queue.read")),
    hid: str = Depends(get_hospital_id),
):
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    rx = db.query(Prescription).filter(Prescription.hospital_id == hid)
    return {
        "pending": rx.filter(Prescription.status.in_([PrescriptionStatus.ISSUED, PrescriptionStatus.DRAFT])).count(),
        "dispensed_today": rx.filter(Prescription.status == PrescriptionStatus.DISPENSED,
                                     Prescription.dispensed_date >= today).count(),
        "low_stock": db.query(Drug).filter(Drug.hospital_id == hid, Drug.quantity_in_stock <= Drug.reorder_level).count(),
    }


@router.get("/patients/{patient_id}/medications")
def get_patient_medications(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("prescription.read")),
    hid: str = Depends(get_hospital_id),
):
    if not db.query(Patient.id).filter(Patient.patient_id == patient_id, Patient.hospital_id == hid).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    meds = (
        db.query(Prescription)
        .filter(Prescription.patient_id == patient_id, Prescription.hospital_id == hid)
        .order_by(Prescription.prescribed_date.desc())
        .all()
    )
    return {
        "patient_id": patient_id,
        "total": len(meds),
        "medications": [
            {
                "prescription_id": m.prescription_id,
                "medication_name": m.medication_name,
                "dose": m.dose,
                "route": m.route,
                "frequency": m.frequency,
                "duration": m.duration,
                "doctor_name": m.doctor_name,
                "instructions": m.special_instructions or m.instructions,
                "status": m.status,
                "prescribed_date": m.prescribed_date,
                "dispensed_date": m.dispensed_date,
            }
            for m in meds
        ],
    }


@router.get("/patients/{patient_id}/medication-list")
def medication_list(
    patient_id: str,
    format: str = Query("json", pattern="^(json|pdf)$"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("prescription.read", "medication.list.print")),
    hid: str = Depends(get_hospital_id),
):
    data = PharmacyService.prepare_medication_list(db, hid, patient_id)
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    if format == "pdf":
        pdf = generate_medication_list_pdf(
            patient_id=data["patient_id"],
            patient_name=data["patient_name"],
            medications=data["medications"],
        )
        return Response(content=pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{patient_id}-medication-list.pdf"'})
    return data


@router.post("/prescriptions/{prescription_id}/dispense")
def dispense_prescription(
    prescription_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("prescription.dispense")),
    hid: str = Depends(get_hospital_id),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
):
    endpoint = f"/pharmacy/prescriptions/{prescription_id}/dispense"
    replayed = idempotency.replay(db, current_user, idempotency_key, endpoint)
    if replayed:
        return replayed
    try:
        result = PharmacyService.dispense_prescription(db, hid, prescription_id)
    except LookupError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found") from None
    except StockError as exc:
        raise _stock_error(exc) from None
    rx = db.query(Prescription).filter(Prescription.prescription_id == prescription_id,
                                       Prescription.hospital_id == hid).first()
    if rx is not None:
        rx.dispensed_by_id = current_user.get("user_id")
        rx.dispensed_by_name = record_service.staff_name(db, current_user)
        db.commit()
    AuditService.log_for_user(db, current_user, "PRESCRIPTION_DISPENSED", f"/pharmacy/prescriptions/{prescription_id}/dispense",
                              "POST", f"Dispensed {result['quantity']} of drug {result['drug_id']} for {prescription_id}")
    idempotency.save(db, current_user, idempotency_key, endpoint, 200, result)
    return result
