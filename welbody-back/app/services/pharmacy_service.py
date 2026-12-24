"""
Drug inventory and dispensing.

Every method is scoped to one hospital. Stock changes lock the drug row
(SELECT ... FOR UPDATE) so concurrent dispenses cannot oversell.
"""
from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.drug import Drug
from app.models.patient import Patient
from app.models.prescription import Prescription, PrescriptionStatus
from app.schemas.pharmacy import DrugCreate, DrugUpdate


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class StockError(Exception):
    def __init__(self, message: str, available: Optional[int] = None):
        super().__init__(message)
        self.message = message
        self.available = available


class PharmacyService:
    @staticmethod
    def generate_drug_id() -> str:
        return f"DRG-{_utcnow().strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"

    @staticmethod
    def _drug_query(db: Session, hospital_id: str):
        return db.query(Drug).filter(Drug.hospital_id == hospital_id)

    @staticmethod
    def list_drugs(db: Session, hospital_id: str, skip: int = 0, limit: int = 50) -> List[Drug]:
        return PharmacyService._drug_query(db, hospital_id).order_by(Drug.name).offset(skip).limit(limit).all()

    @staticmethod
    def get_drug(db: Session, hospital_id: str, drug_id: str, lock: bool = False) -> Optional[Drug]:
        q = PharmacyService._drug_query(db, hospital_id).filter(Drug.drug_id == drug_id)
        if lock:
            q = q.with_for_update()
        return q.first()

    @staticmethod
    def create_drug(db: Session, hospital_id: str, drug_data: DrugCreate) -> Drug:
        data = drug_data.model_dump()
        # Client-supplied IDs are global-unique and could collide with (or probe) other hospitals' IDs.
        data.pop("drug_id", None)
        drug = Drug(
            drug_id=PharmacyService.generate_drug_id(),
            hospital_id=hospital_id,
            **data,
            is_available=(drug_data.quantity_in_stock > 0),
        )
        db.add(drug)
        db.commit()
        db.refresh(drug)
        return drug

    @staticmethod
    def update_drug(db: Session, hospital_id: str, drug_id: str, data: DrugUpdate) -> Optional[Drug]:
        drug = PharmacyService.get_drug(db, hospital_id, drug_id, lock=True)
        if not drug:
            return None
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(drug, field, value)
        drug.is_available = (drug.quantity_in_stock or 0) > 0
        drug.updated_at = _utcnow()
        db.commit()
        db.refresh(drug)
        return drug

    @staticmethod
    def delete_drug(db: Session, hospital_id: str, drug_id: str) -> bool:
        drug = PharmacyService.get_drug(db, hospital_id, drug_id)
        if not drug:
            return False
        db.delete(drug)
        db.commit()
        return True

    @staticmethod
    def update_stock(db: Session, hospital_id: str, drug_id: str, quantity: int, operation: str = "set") -> Optional[Drug]:
        if quantity < 0:
            raise StockError("Quantity must not be negative")
        drug = PharmacyService.get_drug(db, hospital_id, drug_id, lock=True)
        if not drug:
            return None
        current = drug.quantity_in_stock or 0
        if operation == "set":
            drug.quantity_in_stock = quantity
        elif operation == "increment":
            drug.quantity_in_stock = current + quantity
        elif operation == "decrement":
            if quantity > current:
                db.rollback()
                raise StockError("Insufficient stock", available=current)
            drug.quantity_in_stock = current - quantity
        drug.is_available = drug.quantity_in_stock > 0
        drug.updated_at = _utcnow()
        db.commit()
        db.refresh(drug)
        return drug

    @staticmethod
    def update_availability(db: Session, hospital_id: str, drug_id: str, is_available: bool) -> Optional[Drug]:
        drug = PharmacyService.get_drug(db, hospital_id, drug_id, lock=True)
        if not drug:
            return None
        drug.is_available = is_available
        drug.updated_at = _utcnow()
        db.commit()
        db.refresh(drug)
        return drug

    @staticmethod
    def prepare_medication_list(db: Session, hospital_id: str, patient_id: str) -> Optional[dict]:
        patient = db.query(Patient).filter(Patient.patient_id == patient_id, Patient.hospital_id == hospital_id).first()
        if not patient:
            return None
        prescriptions = (
            db.query(Prescription)
            .filter(Prescription.patient_id == patient_id, Prescription.hospital_id == hospital_id)
            .all()
        )
        return {
            "patient_id": patient_id,
            "patient_name": f"{patient.first_name} {patient.last_name or ''}".strip(),
            "medications": [
                {
                    "prescription_id": p.prescription_id,
                    "medication_name": p.medication_name,
                    "dose": p.dose,
                    "frequency": p.frequency,
                    "duration": p.duration,
                    "instructions": p.instructions,
                }
                for p in prescriptions
            ],
            "generated_at": _utcnow(),
        }

    @staticmethod
    def dispense_prescription(db: Session, hospital_id: str, prescription_id: str) -> dict:
        pres = (
            db.query(Prescription)
            .filter(Prescription.prescription_id == prescription_id, Prescription.hospital_id == hospital_id)
            .with_for_update()
            .first()
        )
        if not pres:
            raise LookupError("Prescription not found")
        if pres.status in (PrescriptionStatus.DISPENSED, PrescriptionStatus.COMPLETED, PrescriptionStatus.CANCELLED):
            db.rollback()
            raise StockError(f"Prescription is already {pres.status.value.lower()}")

        drug = (
            PharmacyService._drug_query(db, hospital_id)
            .filter(func.lower(Drug.name) == (pres.medication_name or "").lower())
            .with_for_update()
            .first()
        )
        if not drug:
            db.rollback()
            raise StockError("Drug not stocked")

        raw_qty = (pres.total_quantity or "").strip()
        qty = int(raw_qty) if raw_qty.isdigit() and int(raw_qty) > 0 else 1
        if (drug.quantity_in_stock or 0) < qty:
            available = drug.quantity_in_stock
            db.rollback()
            raise StockError("Insufficient stock", available=available)

        drug.quantity_in_stock -= qty
        drug.is_available = drug.quantity_in_stock > 0
        drug.updated_at = _utcnow()
        pres.status = PrescriptionStatus.DISPENSED
        pres.dispensed_date = _utcnow()
        pres.dispensed_quantity = qty          # stock forecasting and free-care claims use these
        pres.dispensed_drug_id = drug.drug_id
        db.commit()
        db.refresh(drug)
        return {"success": True, "drug_id": drug.drug_id, "quantity": qty, "remaining": drug.quantity_in_stock}
