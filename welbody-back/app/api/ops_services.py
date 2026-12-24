"""Management: free-care programmes (eligibility, medicines used, monthly claims), medicine
stock forecasting with expiry warnings, and the equipment maintenance log."""
import csv
import io
import json
import re
from datetime import date, datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.core.security import has_permissions
from app.models.clinical_record import ClinicalRecord
from app.models.drug import Drug
from app.models.operations import Equipment, EquipmentEvent, FreeCareEnrolment
from app.models.patient import Patient
from app.models.prescription import Prescription, PrescriptionStatus
from app.services import record_service
from app.services.audit_service import AuditService
from app.services.notification_service import admin_ids, notify
from app.services.ops_common import display_name, me, new_id, parse_date, patient_in_hospital, today, utcnow

router = APIRouter(tags=["operations: services"])

# ------------------------------------------------------------------ free care

# The programmes and what proves eligibility. Edit here to match the national policy.
PROGRAMMES = {
    "Pregnant women": ["Antenatal (ANC) card", "Positive pregnancy test", "Clinical examination"],
    "Breastfeeding mothers": ["Child's health card", "Delivery record", "Clinical examination"],
    "Children under five": ["Birth certificate", "Child health / immunisation card", "Age stated by caregiver"],
    "Other hospital programme": ["Referral letter", "Programme card", "Other document"],
}
Programme = Literal["Pregnant women", "Breastfeeding mothers", "Children under five", "Other hospital programme"]


def _add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 February
        return d.replace(year=d.year + years, day=28)


def _birth_date(p: Patient) -> Optional[date]:
    if p.date_of_birth:
        try:
            return date.fromisoformat(str(p.date_of_birth)[:10])
        except ValueError:
            return None
    return None


def _age_years(p: Patient) -> Optional[float]:
    return record_service.age_years(p)


def _pregnancy(db: Session, patient_id: str) -> Optional[dict]:
    row = db.query(ClinicalRecord).filter(ClinicalRecord.patient_id == patient_id, ClinicalRecord.section == "pregnancy") \
        .order_by(ClinicalRecord.updated_at.desc(), ClinicalRecord.id.desc()).first()
    if not row:
        return None
    try:
        return json.loads(row.data)
    except (TypeError, ValueError):
        return None


def _enrolment_out(e: FreeCareEnrolment) -> dict:
    active = e.status == "Active" and (not e.valid_until or e.valid_until >= today())
    return {"enrolment_id": e.enrolment_id, "patient_id": e.patient_id, "programme": e.programme,
            "evidence": e.evidence, "evidence_reference": e.evidence_reference, "valid_from": e.valid_from,
            "valid_until": e.valid_until, "status": e.status if e.status != "Active" or active else "Expired",
            "active": active, "enrolled_by_name": e.enrolled_by_name, "created_at": e.created_at}


@router.get("/free-care/programmes")
def programmes(current_user: dict = Depends(require_permission("freecare.read"))):
    return {"programmes": [{"name": k, "evidence": v} for k, v in PROGRAMMES.items()]}


@router.get("/free-care/patients/{patient_id}")
def patient_free_care(patient_id: str, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_permission("freecare.read")),
                      hospital_id: str = Depends(get_hospital_id)):
    p = patient_in_hospital(db, hospital_id, patient_id)
    rows = db.query(FreeCareEnrolment).filter(FreeCareEnrolment.patient_id == patient_id) \
        .order_by(FreeCareEnrolment.created_at.desc(), FreeCareEnrolment.id.desc()).all()
    enrolments = [_enrolment_out(e) for e in rows]
    active = {e["programme"] for e in enrolments if e["active"]}
    hints = []
    years = _age_years(p)
    if years is not None and years < 5 and "Children under five" not in active:
        born = _birth_date(p)
        hints.append({"programme": "Children under five", "reason": f"Age {years:.1f} years",
                      "valid_until": _add_years(born, 5).isoformat() if born else None})
    # Pregnancy is clinical: only those who may read the record see this hint.
    if has_permissions(current_user.get("role"), "record.read") and "Pregnant women" not in active:
        preg = _pregnancy(db, patient_id)
        if preg and preg.get("status") == "Pregnant":
            edd = preg.get("edd")
            until = (date.fromisoformat(edd) + timedelta(days=42)).isoformat() if edd else None
            hints.append({"programme": "Pregnant women", "reason": "Pregnancy recorded" + (f", due {edd}" if edd else ""),
                          "valid_until": until})
    return {"patient_id": patient_id, "covered": bool(active), "active_programmes": sorted(active),
            "enrolments": enrolments, "suggestions": hints}


class EnrolIn(BaseModel):
    programme: Programme
    evidence: str = Field(min_length=2, max_length=100)
    evidence_reference: Optional[str] = Field(None, max_length=100)
    valid_until: Optional[str] = None


@router.post("/free-care/patients/{patient_id}/enrol", status_code=status.HTTP_201_CREATED)
def enrol(patient_id: str, payload: EnrolIn, db: Session = Depends(get_db),
          current_user: dict = Depends(require_permission("freecare.enrol")), hospital_id: str = Depends(get_hospital_id)):
    p = patient_in_hospital(db, hospital_id, patient_id)
    if payload.evidence not in PROGRAMMES[payload.programme]:
        raise HTTPException(status_code=422, detail=f"Evidence: choose one of {', '.join(PROGRAMMES[payload.programme])}")
    until = parse_date(payload.valid_until, "Valid until")
    if payload.programme == "Children under five":
        years = _age_years(p)
        if years is None:
            raise HTTPException(status_code=422, detail="Record the child's date of birth or age first")
        if years >= 5:
            raise HTTPException(status_code=422, detail=f"Not eligible: the child is {int(years)} years old")
        born = _birth_date(p)
        if born:
            until = min(until, _add_years(born, 5).isoformat()) if until else _add_years(born, 5).isoformat()
    if payload.programme in ("Pregnant women", "Breastfeeding mothers") and (p.gender or "").upper() in ("M", "MALE"):
        raise HTTPException(status_code=422, detail="Not eligible: this programme is for women")
    if until and until < today():
        raise HTTPException(status_code=422, detail="Valid until: this date has passed")
    if db.query(FreeCareEnrolment).filter(FreeCareEnrolment.patient_id == patient_id,
                                          FreeCareEnrolment.programme == payload.programme,
                                          FreeCareEnrolment.status == "Active").first():
        raise HTTPException(status_code=409, detail="Already enrolled in this programme")
    e = FreeCareEnrolment(enrolment_id=new_id("FCE"), hospital_id=hospital_id, patient_id=patient_id,
                          programme=payload.programme, evidence=payload.evidence,
                          evidence_reference=payload.evidence_reference, valid_from=today(), valid_until=until,
                          status="Active", enrolled_by_name=display_name(me(db, current_user)))
    db.add(e)
    db.commit()
    AuditService.log_for_user(db, current_user, "FREE_CARE_ENROLLED", f"/free-care/patients/{patient_id}/enrol", "POST",
                              f"{e.enrolment_id} {e.programme}", patient_id=patient_id)
    return _enrolment_out(e)


@router.post("/free-care/enrolments/{enrolment_id}/end")
def end_enrolment(enrolment_id: str, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission("freecare.enrol")),
                  hospital_id: str = Depends(get_hospital_id)):
    e = db.query(FreeCareEnrolment).filter(FreeCareEnrolment.enrolment_id == enrolment_id,
                                           FreeCareEnrolment.hospital_id == hospital_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Enrolment not found")
    e.status, e.ended_at = "Ended", utcnow()
    if not e.valid_until or e.valid_until > today():
        e.valid_until = today()
    db.commit()
    return _enrolment_out(e)


def _claim_lines(db: Session, hospital_id: str, month: str) -> list[dict]:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise HTTPException(status_code=422, detail="Month: use YYYY-MM")
    first = datetime.fromisoformat(f"{month}-01")
    after = (first + timedelta(days=32)).replace(day=1)
    enrolments = db.query(FreeCareEnrolment).filter(FreeCareEnrolment.hospital_id == hospital_id).all()
    by_patient: dict[str, list[FreeCareEnrolment]] = {}
    for e in enrolments:
        by_patient.setdefault(e.patient_id, []).append(e)
    if not by_patient:
        return []
    rx = db.query(Prescription).filter(Prescription.hospital_id == hospital_id,
                                       Prescription.status.in_([PrescriptionStatus.DISPENSED, PrescriptionStatus.COMPLETED]),
                                       Prescription.dispensed_date >= first, Prescription.dispensed_date < after,
                                       Prescription.patient_id.in_(list(by_patient))) \
        .order_by(Prescription.dispensed_date).all()
    drugs = {d.drug_id: d for d in db.query(Drug).filter(Drug.hospital_id == hospital_id)}
    by_name = {d.name.lower(): d for d in drugs.values()}
    numbers = {p.patient_id: p.hospital_number for p in db.query(Patient).filter(Patient.patient_id.in_(list(by_patient)))}
    lines = []
    for r in rx:
        day = r.dispensed_date.date().isoformat()
        cover = next((e for e in by_patient[r.patient_id]
                      if e.valid_from <= day and (not e.valid_until or e.valid_until >= day)), None)
        if not cover:
            continue
        drug = drugs.get(r.dispensed_drug_id) or by_name.get((r.medication_name or "").lower())
        qty = r.dispensed_quantity or (int(r.total_quantity) if (r.total_quantity or "").strip().isdigit() else 1)
        cost = drug.unit_cost if drug and drug.unit_cost is not None else None
        lines.append({"date": day, "programme": cover.programme, "patient_id": r.patient_id,
                      "hospital_number": numbers.get(r.patient_id), "prescription_id": r.prescription_id,
                      "medicine": r.medication_name, "strength": drug.strength if drug else None, "quantity": qty,
                      "unit_cost": cost, "line_cost": round(cost * qty, 2) if cost is not None else None})
    return lines


@router.get("/free-care/claims")
def claims(month: str = Query(...), db: Session = Depends(get_db),
           current_user: dict = Depends(require_permission("freecare.claims")), hospital_id: str = Depends(get_hospital_id)):
    lines = _claim_lines(db, hospital_id, month)
    programmes_out = []
    for name in PROGRAMMES:
        mine = [x for x in lines if x["programme"] == name]
        if mine:
            programmes_out.append({"programme": name, "patients": len({x["patient_id"] for x in mine}),
                                   "items": len(mine), "quantity": sum(x["quantity"] for x in mine),
                                   "cost": round(sum(x["line_cost"] or 0 for x in mine), 2),
                                   "uncosted_items": sum(1 for x in mine if x["line_cost"] is None)})
    medicines: dict[str, dict] = {}
    for x in lines:
        m = medicines.setdefault(x["medicine"], {"medicine": x["medicine"], "quantity": 0, "cost": 0.0})
        m["quantity"] += x["quantity"]
        m["cost"] = round(m["cost"] + (x["line_cost"] or 0), 2)
    enrolled = db.query(FreeCareEnrolment).filter(FreeCareEnrolment.hospital_id == hospital_id,
                                                  FreeCareEnrolment.status == "Active").count()
    return {"month": month, "lines": lines, "programmes": programmes_out,
            "medicines": sorted(medicines.values(), key=lambda m: -m["quantity"]),
            "total_cost": round(sum(x["line_cost"] or 0 for x in lines), 2), "enrolled_now": enrolled}


@router.get("/free-care/claims.csv")
def claims_csv(month: str = Query(...), db: Session = Depends(get_db),
               current_user: dict = Depends(require_permission("freecare.claims")),
               hospital_id: str = Depends(get_hospital_id)):
    lines = _claim_lines(db, hospital_id, month)
    buf = io.StringIO()
    cols = ["date", "programme", "patient_id", "hospital_number", "prescription_id", "medicine", "strength",
            "quantity", "unit_cost", "line_cost"]
    writer = csv.DictWriter(buf, fieldnames=cols)
    writer.writeheader()
    for x in lines:
        writer.writerow({k: ("" if x[k] is None else x[k]) for k in cols})
    AuditService.log_for_user(db, current_user, "FREE_CARE_CLAIMS_EXPORTED", "/free-care/claims.csv", "GET",
                              f"{month}: {len(lines)} line(s)")
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="free-care-claims-{month}.csv"'})


# ------------------------------------------------------------------ stock forecasting

_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%m/%Y", "%Y-%m", "%m-%Y")


def expiry_date(raw: Optional[str]) -> Optional[date]:
    """Expiry as written on the stock card. Month-only dates mean the end of that month."""
    text = (raw or "").strip()
    if not text:
        return None
    for fmt in _DATE_FORMATS:
        try:
            d = datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
        if "%d" not in fmt:
            d = (d.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        return d
    return None


@router.get("/stock/forecast")
def forecast(window_days: int = Query(30, ge=7, le=180), db: Session = Depends(get_db),
             current_user: dict = Depends(require_permission("inventory.drug.read")),
             hospital_id: str = Depends(get_hospital_id)):
    since = utcnow() - timedelta(days=window_days)
    drugs = db.query(Drug).filter(Drug.hospital_id == hospital_id).order_by(Drug.name).all()
    by_name = {d.name.lower(): d.drug_id for d in drugs}
    used: dict[str, int] = {}
    for r in db.query(Prescription).filter(
            Prescription.hospital_id == hospital_id, Prescription.dispensed_date >= since,
            Prescription.status.in_([PrescriptionStatus.DISPENSED, PrescriptionStatus.COMPLETED])):
        drug_id = r.dispensed_drug_id or by_name.get((r.medication_name or "").lower())
        if drug_id:
            qty = r.dispensed_quantity or (int(r.total_quantity) if (r.total_quantity or "").strip().isdigit() else 1)
            used[drug_id] = used.get(drug_id, 0) + qty
    now = utcnow().date()
    rows = []
    for d in drugs:
        stock = d.quantity_in_stock or 0
        u = used.get(d.drug_id, 0)
        per_day = u / window_days
        days_left = int(stock / per_day) if per_day > 0 else None
        exp = expiry_date(d.expiration_date)
        exp_days = (exp - now).days if exp else None
        if stock <= 0:
            state = "Out of stock"
        elif days_left is not None and days_left <= 7:
            state = "Runs out within 7 days"
        elif days_left is not None and days_left <= 30:
            state = "Runs out within 30 days"
        elif stock <= (d.reorder_level or 0):
            state = "Below reorder level"
        else:
            state = "OK"
        # Expiry beats stock level: stock that expires before it is used is waste.
        if exp_days is not None and exp_days < 0:
            expiry_state = "Expired"
        elif exp_days is not None and exp_days <= 90:
            expiry_state = "Expires within 90 days"
        else:
            expiry_state = None
        unused_at_expiry = max(0, round(stock - per_day * exp_days)) if (exp_days is not None and exp_days >= 0) else None
        reorder = max(0, round(per_day * 30 + (d.reorder_level or 0) - stock)) if (per_day > 0 or stock <= (d.reorder_level or 0)) else 0
        rows.append({"drug_id": d.drug_id, "name": d.name, "strength": d.strength, "formulation": d.formulation,
                     "stock": stock, "reorder_level": d.reorder_level or 0, "used_in_window": u,
                     "per_day": round(per_day, 2), "days_left": days_left,
                     "runs_out_on": (now + timedelta(days=days_left)).isoformat() if days_left is not None else None,
                     "state": state, "expiration_date": d.expiration_date, "expires_on": exp.isoformat() if exp else None,
                     "expiry_days": exp_days, "expiry_state": expiry_state,
                     "likely_unused_at_expiry": unused_at_expiry if unused_at_expiry else None,
                     "suggested_order": reorder})
    order = {"Out of stock": 0, "Runs out within 7 days": 1, "Runs out within 30 days": 2, "Below reorder level": 3, "OK": 4}
    rows.sort(key=lambda r: (order[r["state"]], r["days_left"] if r["days_left"] is not None else 10**6, r["name"].lower()))
    return {"window_days": window_days, "drugs": rows, "summary": {
        **{k: sum(1 for r in rows if r["state"] == k) for k in order},
        "expired": sum(1 for r in rows if r["expiry_state"] == "Expired"),
        "expiring": sum(1 for r in rows if r["expiry_state"] == "Expires within 90 days"),
    }}


# ------------------------------------------------------------------ equipment

EQUIPMENT_STATUSES = ("Working", "Needs service", "Faulty", "Out of service")


class EquipmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    category: Optional[str] = Field(None, max_length=60)
    serial_number: Optional[str] = Field(None, max_length=100)
    location: Optional[str] = Field(None, max_length=150)
    status: Literal["Working", "Needs service", "Faulty", "Out of service"] = "Working"
    last_service_date: Optional[str] = None
    service_interval_days: Optional[int] = Field(None, ge=1, le=3650)
    next_service_date: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=2000)


def _next_service(last: Optional[str], interval: Optional[int], given: Optional[str]) -> Optional[str]:
    if given:
        return given
    if last and interval:
        return (date.fromisoformat(last) + timedelta(days=interval)).isoformat()
    return None


def _equipment_out(e: Equipment, open_faults: int = 0) -> dict:
    t = today()
    if not e.next_service_date:
        service = "Not scheduled"
    elif e.next_service_date < t:
        service = "Overdue"
    elif e.next_service_date <= (date.fromisoformat(t) + timedelta(days=30)).isoformat():
        service = "Due soon"
    else:
        service = "OK"
    return {"equipment_id": e.equipment_id, "name": e.name, "category": e.category, "serial_number": e.serial_number,
            "location": e.location, "status": e.status, "last_service_date": e.last_service_date,
            "service_interval_days": e.service_interval_days, "next_service_date": e.next_service_date,
            "service_state": service, "notes": e.notes, "open_faults": open_faults, "updated_at": e.updated_at}


def _event_out(v: EquipmentEvent) -> dict:
    return {"event_id": v.event_id, "kind": v.kind, "description": v.description, "status": v.status,
            "reported_by_name": v.reported_by_name, "reported_by_role": v.reported_by_role,
            "resolved_by_name": v.resolved_by_name, "resolved_at": v.resolved_at, "created_at": v.created_at}


def _equipment(db: Session, hospital_id: str, equipment_id: str) -> Equipment:
    e = db.query(Equipment).filter(Equipment.equipment_id == equipment_id, Equipment.hospital_id == hospital_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Equipment not found")
    return e


def _open_faults(db: Session, hospital_id: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for v in db.query(EquipmentEvent).filter(EquipmentEvent.hospital_id == hospital_id, EquipmentEvent.kind == "Fault",
                                             EquipmentEvent.status == "Open"):
        counts[v.equipment_id] = counts.get(v.equipment_id, 0) + 1
    return counts


@router.get("/equipment")
def list_equipment(db: Session = Depends(get_db), current_user: dict = Depends(require_permission("equipment.read")),
                   hospital_id: str = Depends(get_hospital_id)):
    faults = _open_faults(db, hospital_id)
    items = [_equipment_out(e, faults.get(e.equipment_id, 0)) for e in
             db.query(Equipment).filter(Equipment.hospital_id == hospital_id).order_by(Equipment.name).all()]
    rank = {"Out of service": 0, "Faulty": 1, "Needs service": 2, "Working": 3}
    items.sort(key=lambda x: (rank[x["status"]], {"Overdue": 0, "Due soon": 1}.get(x["service_state"], 2), x["name"].lower()))
    return {"equipment": items, "summary": {
        **{s: sum(1 for x in items if x["status"] == s) for s in EQUIPMENT_STATUSES},
        "service_overdue": sum(1 for x in items if x["service_state"] == "Overdue"),
        "service_due_soon": sum(1 for x in items if x["service_state"] == "Due soon"),
        "open_faults": sum(faults.values())}}


@router.post("/equipment", status_code=status.HTTP_201_CREATED)
def add_equipment(payload: EquipmentIn, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission("equipment.manage")),
                  hospital_id: str = Depends(get_hospital_id)):
    last = parse_date(payload.last_service_date, "Last service")
    e = Equipment(equipment_id=new_id("EQP"), hospital_id=hospital_id, name=payload.name.strip(), category=payload.category,
                  serial_number=payload.serial_number, location=payload.location, status=payload.status,
                  last_service_date=last, service_interval_days=payload.service_interval_days,
                  next_service_date=_next_service(last, payload.service_interval_days,
                                                  parse_date(payload.next_service_date, "Next service")),
                  notes=payload.notes)
    db.add(e)
    db.commit()
    return _equipment_out(e)


@router.put("/equipment/{equipment_id}")
def update_equipment(equipment_id: str, payload: EquipmentIn, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_permission("equipment.manage")),
                     hospital_id: str = Depends(get_hospital_id)):
    e = _equipment(db, hospital_id, equipment_id)
    last = parse_date(payload.last_service_date, "Last service")
    for k in ("name", "category", "serial_number", "location", "status", "service_interval_days", "notes"):
        setattr(e, k, getattr(payload, k))
    e.last_service_date = last
    e.next_service_date = _next_service(last, payload.service_interval_days,
                                        parse_date(payload.next_service_date, "Next service"))
    db.commit()
    return _equipment_out(e, _open_faults(db, hospital_id).get(equipment_id, 0))


@router.delete("/equipment/{equipment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_equipment(equipment_id: str, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_permission("equipment.manage")),
                     hospital_id: str = Depends(get_hospital_id)):
    e = _equipment(db, hospital_id, equipment_id)
    db.query(EquipmentEvent).filter(EquipmentEvent.equipment_id == equipment_id).delete()
    db.delete(e)
    db.commit()


@router.get("/equipment/{equipment_id}")
def equipment_detail(equipment_id: str, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_permission("equipment.read")),
                     hospital_id: str = Depends(get_hospital_id)):
    e = _equipment(db, hospital_id, equipment_id)
    events = db.query(EquipmentEvent).filter(EquipmentEvent.equipment_id == equipment_id) \
        .order_by(EquipmentEvent.created_at.desc(), EquipmentEvent.id.desc()).limit(100).all()
    return {**_equipment_out(e, sum(1 for v in events if v.kind == "Fault" and v.status == "Open")),
            "events": [_event_out(v) for v in events]}


class FaultIn(BaseModel):
    description: str = Field(min_length=3, max_length=2000)
    status: Literal["Needs service", "Faulty", "Out of service"] = "Faulty"


@router.post("/equipment/{equipment_id}/faults", status_code=status.HTTP_201_CREATED)
def report_fault(equipment_id: str, payload: FaultIn, db: Session = Depends(get_db),
                 current_user: dict = Depends(require_permission("equipment.report")),
                 hospital_id: str = Depends(get_hospital_id)):
    e = _equipment(db, hospital_id, equipment_id)
    reporter = me(db, current_user)
    v = EquipmentEvent(event_id=new_id("EQE"), hospital_id=hospital_id, equipment_id=equipment_id, kind="Fault",
                       description=payload.description.strip(), reported_by_name=display_name(reporter),
                       reported_by_role=reporter.role, status="Open")
    db.add(v)
    worse = {"Working": 0, "Needs service": 1, "Faulty": 2, "Out of service": 3}
    if worse[payload.status] > worse[e.status]:
        e.status = payload.status
    notify(db, hospital_id, admin_ids(db, hospital_id), "equipment", f"Fault reported: {e.name}",
           f"{e.location or 'No location'} · by {display_name(reporter)}", "/equipment")
    db.commit()
    return _event_out(v)


class ServiceIn(BaseModel):
    kind: Literal["Service", "Repair", "Note"] = "Service"
    description: str = Field(min_length=3, max_length=2000)
    done_on: Optional[str] = None
    resolve_faults: bool = True


@router.post("/equipment/{equipment_id}/service", status_code=status.HTTP_201_CREATED)
def record_service_visit(equipment_id: str, payload: ServiceIn, db: Session = Depends(get_db),
                         current_user: dict = Depends(require_permission("equipment.manage")),
                         hospital_id: str = Depends(get_hospital_id)):
    e = _equipment(db, hospital_id, equipment_id)
    who = display_name(me(db, current_user))
    day = parse_date(payload.done_on, "Date") or today()
    db.add(EquipmentEvent(event_id=new_id("EQE"), hospital_id=hospital_id, equipment_id=equipment_id, kind=payload.kind,
                          description=payload.description.strip(), reported_by_name=who, reported_by_role="ADMIN"))
    if payload.kind in ("Service", "Repair"):
        if payload.kind == "Service":
            e.last_service_date = day
            e.next_service_date = _next_service(day, e.service_interval_days, None)
        if payload.resolve_faults:
            for v in db.query(EquipmentEvent).filter(EquipmentEvent.equipment_id == equipment_id,
                                                     EquipmentEvent.kind == "Fault", EquipmentEvent.status == "Open"):
                v.status, v.resolved_by_name, v.resolved_at = "Resolved", who, utcnow()
            e.status = "Working"
    db.commit()
    return equipment_detail(equipment_id, db, current_user, hospital_id)
