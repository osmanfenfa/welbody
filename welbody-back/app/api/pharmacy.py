from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session
from typing import List
from app.core.dependencies import get_db, get_hospital_id, require_roles
from app.models.drug import Drug
from app.models.prescription import Prescription
from app.schemas.pharmacy import (
    AvailabilityUpdateRequest,
    DrugCreate,
    DrugResponse,
    DrugUpdate,
    StockUpdateRequest,
)
from app.services.pharmacy_service import PharmacyService
from app.utils.pdf_generator import generate_medication_list_pdf

router = APIRouter(
    prefix="/pharmacy",
    tags=["pharmacy"],
    dependencies=[Depends(require_roles("PHARMACIST", "ADMIN"))],
)


def _hid(hospital_id: str = Depends(get_hospital_id)) -> str:
    return hospital_id


@router.get("/drugs", response_model=List[DrugResponse])
def list_drugs(skip: int = 0, limit: int = 50, db: Session = Depends(get_db), hid: str = Depends(_hid)):
    return db.query(Drug).filter(Drug.hospital_id == hid).order_by(Drug.name).offset(skip).limit(limit).all()


@router.post("/drugs", response_model=DrugResponse)
def create_drug(drug: DrugCreate, db: Session = Depends(get_db), hid: str = Depends(_hid)):
    created = PharmacyService.create_drug(db, drug)
    created.hospital_id = hid
    db.commit()
    db.refresh(created)
    return created


@router.get("/drugs/{drug_id}", response_model=DrugResponse)
def get_drug(drug_id: str, db: Session = Depends(get_db), hid: str = Depends(_hid)):
    d = db.query(Drug).filter(Drug.drug_id == drug_id, Drug.hospital_id == hid).first()
    if not d:
        raise HTTPException(status_code=404, detail="Drug not found")
    return d


@router.put("/drugs/{drug_id}", response_model=DrugResponse)
def update_drug(drug_id: str, data: DrugUpdate, db: Session = Depends(get_db), hid: str = Depends(_hid)):
    d = db.query(Drug).filter(Drug.drug_id == drug_id, Drug.hospital_id == hid).first()
    if not d:
        raise HTTPException(status_code=404, detail="Drug not found")
    return PharmacyService.update_drug(db, drug_id, data)


@router.put("/drugs/{drug_id}/stock", response_model=DrugResponse)
def update_stock(drug_id: str, req: StockUpdateRequest, db: Session = Depends(get_db), hid: str = Depends(_hid)):
    d = db.query(Drug).filter(Drug.drug_id == drug_id, Drug.hospital_id == hid).first()
    if not d:
        raise HTTPException(status_code=404, detail="Drug not found")
    return PharmacyService.update_stock(db, drug_id, req.quantity, operation=req.operation)


@router.put("/drugs/{drug_id}/availability", response_model=DrugResponse)
def update_availability(drug_id: str, req: AvailabilityUpdateRequest, db: Session = Depends(get_db), hid: str = Depends(_hid)):
    d = db.query(Drug).filter(Drug.drug_id == drug_id, Drug.hospital_id == hid).first()
    if not d:
        raise HTTPException(status_code=404, detail="Drug not found")
    return PharmacyService.update_availability(db, drug_id, req.is_available)


@router.get("/patients/{patient_id}/medications")
def get_patient_medications(patient_id: str, db: Session = Depends(get_db), hid: str = Depends(_hid)):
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
    hid: str = Depends(_hid),
):
    data = PharmacyService.prepare_medication_list(db, patient_id)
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
def dispense_prescription(prescription_id: str, db: Session = Depends(get_db), hid: str = Depends(_hid)):
    prx = db.query(Prescription).filter(Prescription.prescription_id == prescription_id, Prescription.hospital_id == hid).first()
    if not prx:
        raise HTTPException(status_code=404, detail="Prescription not found")
    res = PharmacyService.dispense_prescription(db, prescription_id)
    if res.get("error"):
        raise HTTPException(status_code=400, detail=res.get("error"))
    return res
