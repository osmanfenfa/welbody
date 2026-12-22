"""Medical supply inventory. Every method is scoped to one hospital; stock changes lock the row."""
from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.supply import Supply
from app.services.pharmacy_service import StockError


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class InventoryService:
    @staticmethod
    def generate_supply_id() -> str:
        return f"SUP-{_utcnow().strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"

    @staticmethod
    def list_supplies(db: Session, hospital_id: str, skip: int = 0, limit: int = 100) -> List[Supply]:
        return (
            db.query(Supply).filter(Supply.hospital_id == hospital_id)
            .order_by(Supply.name).offset(skip).limit(limit).all()
        )

    @staticmethod
    def get_supply(db: Session, hospital_id: str, supply_id: str, lock: bool = False) -> Optional[Supply]:
        q = db.query(Supply).filter(Supply.supply_id == supply_id, Supply.hospital_id == hospital_id)
        if lock:
            q = q.with_for_update()
        return q.first()

    @staticmethod
    def create_supply(db: Session, hospital_id: str, data: dict) -> Supply:
        data = {k: v for k, v in data.items() if k != "supply_id"}
        s = Supply(
            supply_id=InventoryService.generate_supply_id(),
            hospital_id=hospital_id,
            **data,
            is_available=(data.get("quantity_in_stock", 0) > 0),
        )
        db.add(s)
        db.commit()
        db.refresh(s)
        return s

    @staticmethod
    def update_supply(db: Session, hospital_id: str, supply_id: str, updates: dict) -> Optional[Supply]:
        s = InventoryService.get_supply(db, hospital_id, supply_id, lock=True)
        if not s:
            return None
        for field, value in updates.items():
            if value is not None and field not in {"supply_id", "hospital_id"} and hasattr(s, field):
                setattr(s, field, value)
        s.is_available = (s.quantity_in_stock or 0) > 0
        s.updated_at = _utcnow()
        db.commit()
        db.refresh(s)
        return s

    @staticmethod
    def delete_supply(db: Session, hospital_id: str, supply_id: str) -> bool:
        s = InventoryService.get_supply(db, hospital_id, supply_id)
        if not s:
            return False
        db.delete(s)
        db.commit()
        return True

    @staticmethod
    def update_supply_stock(db: Session, hospital_id: str, supply_id: str, quantity: int, operation: str = "set") -> Optional[Supply]:
        s = InventoryService.get_supply(db, hospital_id, supply_id, lock=True)
        if not s:
            return None
        current = s.quantity_in_stock or 0
        if operation == "set":
            s.quantity_in_stock = quantity
        elif operation == "increment":
            s.quantity_in_stock = current + quantity
        elif operation == "decrement":
            if quantity > current:
                db.rollback()
                raise StockError("Insufficient stock", available=current)
            s.quantity_in_stock = current - quantity
        s.is_available = s.quantity_in_stock > 0
        s.updated_at = _utcnow()
        db.commit()
        db.refresh(s)
        return s
