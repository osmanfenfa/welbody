"""Patient flow: the ward board (beds free, who is waiting for admission, who is ready to go
home) and shift handover notes (SBAR) for the next shift."""
from datetime import timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core import clinical_forms as cf
from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.models.operations import Bed, HandoverNote, Ward
from app.models.patient import Patient
from app.models.triage import Triage
from app.services.audit_service import AuditService
from app.services.ops_common import (can_see_patient, display_name, me, new_id, parse_date, patient_in_hospital,
                                     patient_label, require_patient, utcnow)

router = APIRouter(tags=["operations: wards"])

BED_STATUSES = ("Free", "Occupied", "Cleaning", "Reserved", "Out of service")
OUTCOMES = {"Discharged": "Discharged", "Transferred": "Transferred", "Referred": "Referred"}


def _initials(p: Patient) -> str:
    return ".".join(x[0].upper() for x in filter(None, [p.first_name, p.last_name]) if x) + "." if p.first_name else "—"


class _Viewer:
    """Names on the board: in full for those who may open the record, initials otherwise."""

    def __init__(self, db: Session, current_user: dict):
        self.db, self.user, self.cache = db, current_user, {}
        self.everyone = current_user.get("role") in ("ADMIN", "TRIAGE")

    def can(self, p: Patient) -> bool:
        if self.everyone:
            return True
        if p.patient_id not in self.cache:
            self.cache[p.patient_id] = can_see_patient(self.db, self.user, p)
        return self.cache[p.patient_id]

    def person(self, p: Optional[Patient]) -> Optional[dict]:
        if not p:
            return None
        full = self.can(p)
        return {"patient_id": p.patient_id, "name": patient_label(p) if full else _initials(p), "can_open": full,
                "sex": p.gender, "age": p.age, "age_unit": p.age_unit}


def _latest_visit(db: Session, patient_id: str) -> Optional[Triage]:
    return db.query(Triage).filter(Triage.patient_id == patient_id).order_by(Triage.created_at.desc(), Triage.id.desc()).first()


def _bed_out(b: Bed, patient: Optional[Patient], viewer: _Viewer) -> dict:
    return {"bed_id": b.bed_id, "ward_id": b.ward_id, "label": b.label, "status": b.status,
            "patient": viewer.person(patient), "encounter_id": b.encounter_id, "occupied_since": b.occupied_since,
            "expected_discharge": b.expected_discharge, "ready_to_go_home": b.ready_to_go_home,
            "ready_marked_by": b.ready_marked_by}


@router.get("/wards/board")
def board(db: Session = Depends(get_db), current_user: dict = Depends(require_permission("ward.read")),
          hospital_id: str = Depends(get_hospital_id)):
    viewer = _Viewer(db, current_user)
    wards = db.query(Ward).filter(Ward.hospital_id == hospital_id).order_by(Ward.name).all()
    beds = db.query(Bed).filter(Bed.hospital_id == hospital_id).all()
    pids = {b.patient_id for b in beds if b.patient_id}
    # Admitted visits (disposition "Admission") of the last month with no bed yet.
    in_bed = {b.encounter_id for b in beds if b.encounter_id}
    admitted = db.query(Triage).filter(Triage.hospital_id == hospital_id, Triage.status == "Admitted",
                                       Triage.updated_at >= utcnow() - timedelta(days=30)) \
        .order_by(Triage.acuity.is_(None), Triage.acuity, Triage.updated_at).all()
    waiting = [v for v in admitted if v.triage_id not in in_bed and v.patient_id not in pids]
    people = {p.patient_id: p for p in db.query(Patient).filter(
        Patient.patient_id.in_(pids | {v.patient_id for v in waiting}))} if (pids or waiting) else {}

    def natural(label: str):
        return (0, int(label), "") if label.isdigit() else (1, 0, label.lower())

    out_wards = []
    for w in wards:
        wb = sorted((b for b in beds if b.ward_id == w.ward_id), key=lambda b: natural(b.label))
        out_wards.append({"ward_id": w.ward_id, "name": w.name, "kind": w.kind,
                          "beds": [_bed_out(b, people.get(b.patient_id), viewer) for b in wb],
                          "free": sum(1 for b in wb if b.status == "Free"), "total": len(wb)})
    counts = {s: sum(1 for b in beds if b.status == s) for s in BED_STATUSES}
    return {
        "wards": out_wards, "counts": counts, "total_beds": len(beds),
        "ready_to_go_home": sum(1 for b in beds if b.ready_to_go_home and b.status == "Occupied"),
        "waiting_for_admission": [{
            "encounter_id": v.triage_id, "encounter_number": v.encounter_number, "category": v.category,
            "colour": cf.triage_colour(v.category), "since": v.updated_at or v.created_at,
            "patient": viewer.person(people.get(v.patient_id)),
        } for v in waiting],
    }


class WardCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    kind: Optional[str] = Field(None, max_length=50)
    beds: int = Field(0, ge=0, le=200)


class BedsAdd(BaseModel):
    labels: list[str] = Field(min_length=1, max_length=200)


@router.post("/wards", status_code=status.HTTP_201_CREATED)
def add_ward(payload: WardCreate, db: Session = Depends(get_db),
             current_user: dict = Depends(require_permission("ward.manage")), hospital_id: str = Depends(get_hospital_id)):
    if db.query(Ward).filter(Ward.hospital_id == hospital_id, Ward.name == payload.name.strip()).first():
        raise HTTPException(status_code=409, detail="A ward with this name exists")
    w = Ward(ward_id=new_id("WRD"), hospital_id=hospital_id, name=payload.name.strip(), kind=payload.kind)
    db.add(w)
    db.flush()  # the ward row must exist before its beds (foreign key)
    for i in range(1, payload.beds + 1):
        db.add(Bed(bed_id=new_id("BED"), hospital_id=hospital_id, ward_id=w.ward_id, label=str(i), status="Free"))
    db.commit()
    AuditService.log_for_user(db, current_user, "WARD_ADDED", "/wards", "POST", f"{w.ward_id} {w.name} ({payload.beds} beds)")
    return {"ward_id": w.ward_id}


def _ward(db: Session, hospital_id: str, ward_id: str) -> Ward:
    w = db.query(Ward).filter(Ward.ward_id == ward_id, Ward.hospital_id == hospital_id).first()
    if not w:
        raise HTTPException(status_code=404, detail="Ward not found")
    return w


@router.post("/wards/{ward_id}/beds", status_code=status.HTTP_201_CREATED)
def add_beds(ward_id: str, payload: BedsAdd, db: Session = Depends(get_db),
             current_user: dict = Depends(require_permission("ward.manage")), hospital_id: str = Depends(get_hospital_id)):
    w = _ward(db, hospital_id, ward_id)
    taken = {b.label for b in db.query(Bed).filter(Bed.ward_id == w.ward_id)}
    labels = [label.strip()[:30] for label in payload.labels if label.strip()]
    clash = [label for label in labels if label in taken]
    if clash or len(set(labels)) != len(labels):
        raise HTTPException(status_code=409, detail=f"Bed already in this ward: {', '.join(clash) or 'repeated label'}")
    for label in labels:
        db.add(Bed(bed_id=new_id("BED"), hospital_id=hospital_id, ward_id=w.ward_id, label=label, status="Free"))
    db.commit()
    return {"added": len(labels)}


@router.delete("/wards/{ward_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ward(ward_id: str, db: Session = Depends(get_db),
                current_user: dict = Depends(require_permission("ward.manage")), hospital_id: str = Depends(get_hospital_id)):
    w = _ward(db, hospital_id, ward_id)
    if db.query(Bed).filter(Bed.ward_id == ward_id, Bed.status == "Occupied").first():
        raise HTTPException(status_code=409, detail="Patients are still in this ward")
    db.query(Bed).filter(Bed.ward_id == ward_id).delete()
    db.delete(w)
    db.commit()


def _bed(db: Session, hospital_id: str, bed_id: str) -> Bed:
    b = db.query(Bed).filter(Bed.bed_id == bed_id, Bed.hospital_id == hospital_id).with_for_update().first()
    if not b:
        raise HTTPException(status_code=404, detail="Bed not found")
    return b


class BedStatus(BaseModel):
    status: Literal["Free", "Cleaning", "Reserved", "Out of service"]


@router.put("/wards/beds/{bed_id}/status")
def set_bed_status(bed_id: str, payload: BedStatus, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission("bed.assign")), hospital_id: str = Depends(get_hospital_id)):
    b = _bed(db, hospital_id, bed_id)
    if b.status == "Occupied":
        raise HTTPException(status_code=409, detail="A patient is in this bed: discharge or move them first")
    b.status = payload.status
    db.commit()
    return _bed_out(b, None, _Viewer(db, current_user))


class Admit(BaseModel):
    patient_id: str
    expected_discharge: Optional[str] = None


@router.post("/wards/beds/{bed_id}/admit")
def admit(bed_id: str, payload: Admit, db: Session = Depends(get_db),
          current_user: dict = Depends(require_permission("bed.assign")), hospital_id: str = Depends(get_hospital_id)):
    b = _bed(db, hospital_id, bed_id)
    if b.status not in ("Free", "Reserved"):
        raise HTTPException(status_code=409, detail=f"This bed is {b.status.lower()}")
    patient = patient_in_hospital(db, hospital_id, payload.patient_id)
    other = db.query(Bed).filter(Bed.hospital_id == hospital_id, Bed.patient_id == patient.patient_id).first()
    if other:
        raise HTTPException(status_code=409, detail="This patient already has a bed; move or discharge them first")
    visit = _latest_visit(db, patient.patient_id)
    if visit and visit.status in cf.OPEN_STATUSES:
        visit.status, visit.disposition, visit.updated_at = "Admitted", "Admission", utcnow()
    b.status, b.patient_id, b.encounter_id = "Occupied", patient.patient_id, visit.triage_id if visit else None
    b.occupied_since, b.ready_to_go_home, b.ready_marked_by = utcnow(), False, None
    b.expected_discharge = parse_date(payload.expected_discharge, "Expected discharge")
    db.commit()
    AuditService.log_for_user(db, current_user, "BED_ADMITTED", f"/wards/beds/{bed_id}/admit", "POST",
                              f"bed {b.label} ({bed_id})", patient_id=patient.patient_id)
    return _bed_out(b, patient, _Viewer(db, current_user))


class Ready(BaseModel):
    ready: bool
    expected_discharge: Optional[str] = None


@router.post("/wards/beds/{bed_id}/ready")
def ready_to_go_home(bed_id: str, payload: Ready, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_permission("bed.discharge")),
                     hospital_id: str = Depends(get_hospital_id)):
    b = _bed(db, hospital_id, bed_id)
    if b.status != "Occupied":
        raise HTTPException(status_code=409, detail="No patient in this bed")
    patient = patient_in_hospital(db, hospital_id, b.patient_id)
    if not can_see_patient(db, current_user, patient):
        raise HTTPException(status_code=403, detail="This patient is not in your care")
    b.ready_to_go_home = payload.ready
    b.ready_marked_by = display_name(me(db, current_user)) if payload.ready else None
    if payload.expected_discharge is not None:
        b.expected_discharge = parse_date(payload.expected_discharge, "Expected discharge")
    db.commit()
    return _bed_out(b, patient, _Viewer(db, current_user))


class Discharge(BaseModel):
    outcome: Literal["Discharged", "Transferred", "Referred"] = "Discharged"


@router.post("/wards/beds/{bed_id}/discharge")
def discharge(bed_id: str, payload: Discharge, db: Session = Depends(get_db),
              current_user: dict = Depends(require_permission("bed.assign")), hospital_id: str = Depends(get_hospital_id)):
    b = _bed(db, hospital_id, bed_id)
    if b.status != "Occupied" or not b.patient_id:
        raise HTTPException(status_code=409, detail="No patient in this bed")
    pid = b.patient_id
    visit = db.query(Triage).filter(Triage.triage_id == b.encounter_id).first() if b.encounter_id else None
    if visit and visit.status == "Admitted":
        visit.status, visit.updated_at = OUTCOMES[payload.outcome], utcnow()
    # The bed is cleaned before the next patient.
    b.status, b.patient_id, b.encounter_id, b.occupied_since = "Cleaning", None, None, None
    b.ready_to_go_home, b.ready_marked_by, b.expected_discharge = False, None, None
    db.commit()
    AuditService.log_for_user(db, current_user, "BED_DISCHARGED", f"/wards/beds/{bed_id}/discharge", "POST",
                              f"bed {b.label}: {payload.outcome}", patient_id=pid)
    return _bed_out(b, None, _Viewer(db, current_user))


class Move(BaseModel):
    to_bed_id: str


@router.post("/wards/beds/{bed_id}/move")
def move(bed_id: str, payload: Move, db: Session = Depends(get_db),
         current_user: dict = Depends(require_permission("bed.assign")), hospital_id: str = Depends(get_hospital_id)):
    src = _bed(db, hospital_id, bed_id)
    dst = _bed(db, hospital_id, payload.to_bed_id)
    if src.status != "Occupied":
        raise HTTPException(status_code=409, detail="No patient in this bed")
    if dst.status not in ("Free", "Reserved"):
        raise HTTPException(status_code=409, detail=f"Bed {dst.label} is {dst.status.lower()}")
    for f in ("patient_id", "encounter_id", "occupied_since", "expected_discharge", "ready_to_go_home", "ready_marked_by"):
        setattr(dst, f, getattr(src, f))
    dst.status = "Occupied"
    pid = src.patient_id
    src.status, src.patient_id, src.encounter_id, src.occupied_since = "Cleaning", None, None, None
    src.ready_to_go_home, src.ready_marked_by, src.expected_discharge = False, None, None
    db.commit()
    AuditService.log_for_user(db, current_user, "BED_MOVED", f"/wards/beds/{bed_id}/move", "POST",
                              f"bed {src.label} -> {dst.label}", patient_id=pid)
    return {"from": src.bed_id, "to": dst.bed_id}


# ------------------------------------------------------------------ handover (SBAR)

class HandoverIn(BaseModel):
    patient_id: str
    situation: str = Field(min_length=3, max_length=4000)
    background: Optional[str] = Field(None, max_length=4000)
    assessment: Optional[str] = Field(None, max_length=4000)
    recommendation: Optional[str] = Field(None, max_length=4000)


def _note_out(n: HandoverNote, patient: Optional[Patient], bed: Optional[str]) -> dict:
    return {"note_id": n.note_id, "patient_id": n.patient_id, "patient_name": patient_label(patient), "bed": bed,
            "situation": n.situation, "background": n.background, "assessment": n.assessment,
            "recommendation": n.recommendation, "author_name": n.author_name, "author_role": n.author_role,
            "acknowledged_by_name": n.acknowledged_by_name, "acknowledged_at": n.acknowledged_at,
            "created_at": n.created_at}


def _beds_by_patient(db: Session, hospital_id: str) -> dict[str, str]:
    wards = {w.ward_id: w.name for w in db.query(Ward).filter(Ward.hospital_id == hospital_id)}
    return {b.patient_id: f"{wards.get(b.ward_id, '')} · bed {b.label}"
            for b in db.query(Bed).filter(Bed.hospital_id == hospital_id, Bed.patient_id.isnot(None))}


@router.get("/handover")
def handover(hours: int = Query(24, ge=1, le=168), patient_id: Optional[str] = None, db: Session = Depends(get_db),
             current_user: dict = Depends(require_permission("handover.read")), hospital_id: str = Depends(get_hospital_id)):
    q = db.query(HandoverNote).filter(HandoverNote.hospital_id == hospital_id,
                                      HandoverNote.created_at >= utcnow() - timedelta(hours=hours))
    if patient_id:
        q = q.filter(HandoverNote.patient_id == patient_id)
    notes = q.order_by(HandoverNote.created_at.desc(), HandoverNote.id.desc()).limit(300).all()
    people = {p.patient_id: p for p in db.query(Patient).filter(Patient.patient_id.in_({n.patient_id for n in notes}))} if notes else {}
    allowed = {pid: can_see_patient(db, current_user, p) for pid, p in people.items()}
    beds = _beds_by_patient(db, hospital_id)
    return {"notes": [_note_out(n, people.get(n.patient_id), beds.get(n.patient_id)) for n in notes
                      if allowed.get(n.patient_id)]}


@router.post("/handover", status_code=status.HTTP_201_CREATED)
def write_handover(payload: HandoverIn, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission("handover.write")), hospital_id: str = Depends(get_hospital_id)):
    patient = require_patient(db, current_user, hospital_id, payload.patient_id)
    author = me(db, current_user)
    n = HandoverNote(note_id=new_id("HND"), hospital_id=hospital_id, patient_id=patient.patient_id,
                     situation=payload.situation.strip(), background=(payload.background or "").strip() or None,
                     assessment=(payload.assessment or "").strip() or None,
                     recommendation=(payload.recommendation or "").strip() or None,
                     author_id=author.user_id, author_name=display_name(author), author_role=author.role,
                     created_at=utcnow())
    db.add(n)
    db.commit()
    AuditService.log_for_user(db, current_user, "HANDOVER_WRITTEN", "/handover", "POST", n.note_id,
                              patient_id=patient.patient_id)
    return _note_out(n, patient, _beds_by_patient(db, hospital_id).get(patient.patient_id))


@router.post("/handover/{note_id}/acknowledge")
def acknowledge(note_id: str, db: Session = Depends(get_db),
                current_user: dict = Depends(require_permission("handover.read")), hospital_id: str = Depends(get_hospital_id)):
    n = db.query(HandoverNote).filter(HandoverNote.note_id == note_id, HandoverNote.hospital_id == hospital_id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Handover note not found")
    patient = require_patient(db, current_user, hospital_id, n.patient_id)
    if n.author_id == current_user["user_id"]:
        raise HTTPException(status_code=409, detail="The next shift acknowledges a handover, not its author")
    n.acknowledged_by_name, n.acknowledged_at = display_name(me(db, current_user)), utcnow()
    db.commit()
    return _note_out(n, patient, _beds_by_patient(db, hospital_id).get(patient.patient_id))
