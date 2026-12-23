from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.schemas.inventory import SupplyCreate, SupplyResponse, SupplyStockUpdateRequest, SupplyUpdate
from app.schemas.pharmacy import DrugCreate, DrugResponse, DrugUpdate, StockUpdateRequest
from app.services.audit_service import AuditService
from app.services.inventory_service import InventoryService
from app.services.pharmacy_service import PharmacyService, StockError

router = APIRouter(prefix="/inventory", tags=["inventory"])


def _not_found(what: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{what} not found")


def _stock_error(exc: StockError) -> HTTPException:
    detail = exc.message if exc.available is None else f"{exc.message} (available: {exc.available})"
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


# ── Drugs ────────────────────────────────────────────────────────────────────

@router.get("/drugs", response_model=List[DrugResponse])
def list_drugs(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.read")),
    hid: str = Depends(get_hospital_id),
):
    return PharmacyService.list_drugs(db, hid, skip=skip, limit=min(limit, 500))


@router.post("/drugs", response_model=DrugResponse, status_code=status.HTTP_201_CREATED)
def create_drug(
    payload: DrugCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.manage")),
    hid: str = Depends(get_hospital_id),
):
    created = PharmacyService.create_drug(db, hid, payload)
    AuditService.log_for_user(db, current_user, "INVENTORY_DRUG_CREATED", "/inventory/drugs", "POST", f"Created drug {created.drug_id}")
    return created


@router.get("/drugs/{drug_id}", response_model=DrugResponse)
def get_drug(
    drug_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.read")),
    hid: str = Depends(get_hospital_id),
):
    drug = PharmacyService.get_drug(db, hid, drug_id)
    if not drug:
        raise _not_found("Drug")
    return drug


@router.put("/drugs/{drug_id}", response_model=DrugResponse)
def update_drug(
    drug_id: str,
    payload: DrugUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.manage")),
    hid: str = Depends(get_hospital_id),
):
    updated = PharmacyService.update_drug(db, hid, drug_id, payload)
    if not updated:
        raise _not_found("Drug")
    AuditService.log_for_user(db, current_user, "INVENTORY_DRUG_UPDATED", f"/inventory/drugs/{drug_id}", "PUT", f"Updated drug {drug_id}")
    return updated


@router.delete("/drugs/{drug_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_drug(
    drug_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.manage")),
    hid: str = Depends(get_hospital_id),
):
    if not PharmacyService.delete_drug(db, hid, drug_id):
        raise _not_found("Drug")
    AuditService.log_for_user(db, current_user, "INVENTORY_DRUG_DELETED", f"/inventory/drugs/{drug_id}", "DELETE", f"Deleted drug {drug_id}")
    return None


@router.put("/drugs/{drug_id}/stock", response_model=DrugResponse)
def update_drug_stock(
    drug_id: str,
    payload: StockUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.drug.update_stock")),
    hid: str = Depends(get_hospital_id),
):
    try:
        updated = PharmacyService.update_stock(db, hid, drug_id, payload.quantity, payload.operation)
    except StockError as exc:
        raise _stock_error(exc) from None
    if not updated:
        raise _not_found("Drug")
    AuditService.log_for_user(db, current_user, "INVENTORY_DRUG_STOCK_UPDATED", f"/inventory/drugs/{drug_id}/stock", "PUT",
                              f"Stock {payload.operation} {payload.quantity} for {drug_id}")
    return updated


# ── Supplies ─────────────────────────────────────────────────────────────────

@router.get("/supplies", response_model=List[SupplyResponse])
def list_supplies(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.supply.read")),
    hid: str = Depends(get_hospital_id),
):
    return InventoryService.list_supplies(db, hid, skip=skip, limit=min(limit, 500))


@router.post("/supplies", response_model=SupplyResponse, status_code=status.HTTP_201_CREATED)
def create_supply(
    payload: SupplyCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.supply.manage")),
    hid: str = Depends(get_hospital_id),
):
    created = InventoryService.create_supply(db, hid, payload.model_dump())
    AuditService.log_for_user(db, current_user, "INVENTORY_SUPPLY_CREATED", "/inventory/supplies", "POST", f"Created supply {created.supply_id}")
    return created


@router.get("/supplies/{supply_id}", response_model=SupplyResponse)
def get_supply(
    supply_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.supply.read")),
    hid: str = Depends(get_hospital_id),
):
    supply = InventoryService.get_supply(db, hid, supply_id)
    if not supply:
        raise _not_found("Supply")
    return supply


@router.put("/supplies/{supply_id}", response_model=SupplyResponse)
def update_supply(
    supply_id: str,
    payload: SupplyUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.supply.manage")),
    hid: str = Depends(get_hospital_id),
):
    updated = InventoryService.update_supply(db, hid, supply_id, payload.model_dump(exclude_unset=True))
    if not updated:
        raise _not_found("Supply")
    AuditService.log_for_user(db, current_user, "INVENTORY_SUPPLY_UPDATED", f"/inventory/supplies/{supply_id}", "PUT", f"Updated supply {supply_id}")
    return updated


@router.delete("/supplies/{supply_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_supply(
    supply_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.supply.manage")),
    hid: str = Depends(get_hospital_id),
):
    if not InventoryService.delete_supply(db, hid, supply_id):
        raise _not_found("Supply")
    AuditService.log_for_user(db, current_user, "INVENTORY_SUPPLY_DELETED", f"/inventory/supplies/{supply_id}", "DELETE", f"Deleted supply {supply_id}")
    return None


@router.put("/supplies/{supply_id}/stock", response_model=SupplyResponse)
def update_supply_stock(
    supply_id: str,
    payload: SupplyStockUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("inventory.supply.manage")),
    hid: str = Depends(get_hospital_id),
):
    try:
        updated = InventoryService.update_supply_stock(db, hid, supply_id, payload.quantity, payload.operation)
    except StockError as exc:
        raise _stock_error(exc) from None
    if not updated:
        raise _not_found("Supply")
    AuditService.log_for_user(db, current_user, "INVENTORY_SUPPLY_STOCK_UPDATED", f"/inventory/supplies/{supply_id}/stock", "PUT",
                              f"Stock {payload.operation} {payload.quantity} for {supply_id}")
    return updated
