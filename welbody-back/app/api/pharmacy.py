from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.models.patient import Patient
from app.models.prescription import Prescription
from app.schemas.pharmacy import (
    AvailabilityUpdateRequest,
    DrugCreate,
    DrugResponse,
    DrugUpdate,
    StockUpdateRequest,
)
from app.services.audit_service import AuditService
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
    skip: int = 0,
    limit: int = 50,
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
):
    try:
        result = PharmacyService.dispense_prescription(db, hid, prescription_id)
    except LookupError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found") from None
    except StockError as exc:
        raise _stock_error(exc) from None
    AuditService.log_for_user(db, current_user, "PRESCRIPTION_DISPENSED", f"/pharmacy/prescriptions/{prescription_id}/dispense",
                              "POST", f"Dispensed {result['quantity']} of drug {result['drug_id']} for {prescription_id}")
    return result
