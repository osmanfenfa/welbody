"""Between administrators and staff: the weekly rota and attendance, shift swaps, leave,
announcements with read receipts, licences and training, and the staff workload view."""
from datetime import date, datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_current_user, get_db, get_hospital_id, require_permission
from app.core.security import STAFF_ROLES, has_permissions
from app.models.assignment import Assignment, AssignmentStatus
from app.models.consultation import Consultation
from app.models.department import Department
from app.models.hospital import Hospital
from app.models.operations import (Announcement, AnnouncementRead, LeaveRequest, Shift, ShiftSwap,
                                   StaffCredential, Task)
from app.models.user import User
from app.services.audit_service import AuditService
from app.services.notification_service import admin_ids, notify
from app.services.ops_common import display_name, me, new_id, parse_date, staff_member, today, utcnow
from app.utils.credential_pdf import build_credential_document, build_credentials_record

router = APIRouter(tags=["operations: staff"])

SHIFT_TIMES = {"Morning": ("08:00", "14:00"), "Afternoon": ("14:00", "20:00"),
               "Night": ("20:00", "08:00"), "Day": ("08:00", "20:00")}
ShiftType = Literal["Morning", "Afternoon", "Night", "Day", "Custom"]
LeaveType = Literal["Annual", "Sick", "Maternity", "Paternity", "Study", "Compassionate", "Unpaid", "Other"]
TIME = r"^([01]\d|2[0-3]):[0-5]\d$"
PENDING_SWAP = ("Waiting for colleague", "Waiting for approval")


def _conflict(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=message)


def _local_now() -> datetime:
    return utcnow() + timedelta(minutes=settings.LOCAL_UTC_OFFSET_MINUTES)


def _shift_window(s: Shift) -> tuple[datetime, datetime]:
    day = date.fromisoformat(s.shift_date)
    start = datetime.combine(day, datetime.strptime(s.start_time, "%H:%M").time())
    end = datetime.combine(day, datetime.strptime(s.end_time, "%H:%M").time())
    if end <= start:  # a night shift ends the next morning
        end += timedelta(days=1)
    return start, end


def _on_leave(db: Session, hospital_id: str, user_id: str, day: str) -> Optional[LeaveRequest]:
    return db.query(LeaveRequest).filter(
        LeaveRequest.hospital_id == hospital_id, LeaveRequest.user_id == user_id, LeaveRequest.status == "Approved",
        LeaveRequest.start_date <= day, LeaveRequest.end_date >= day).first()


def _shift_out(s: Shift) -> dict:
    start, end = _shift_window(s)
    now = _local_now()
    late = bool(s.clock_in_at and s.clock_in_at + timedelta(minutes=settings.LOCAL_UTC_OFFSET_MINUTES) > start + timedelta(minutes=15))
    missed = s.status == "Scheduled" and not s.clock_in_at and now > start + timedelta(minutes=30)
    return {
        "shift_id": s.shift_id, "user_id": s.user_id, "staff_name": s.staff_name, "staff_role": s.staff_role,
        "shift_date": s.shift_date, "shift_type": s.shift_type, "start_time": s.start_time, "end_time": s.end_time,
        "ward": s.ward, "status": s.status, "notes": s.notes,
        "clock_in_at": s.clock_in_at, "clock_out_at": s.clock_out_at,
        "late": late, "not_clocked_in": missed,
        "can_clock_in": s.status == "Scheduled" and not s.clock_in_at and start - timedelta(hours=1) <= now <= end,
        "can_clock_out": bool(s.clock_in_at and not s.clock_out_at),
        "in_progress": start <= now <= end,
    }


def _swap_out(w: ShiftSwap, shift: Optional[Shift]) -> dict:
    return {
        "swap_id": w.swap_id, "shift_id": w.shift_id, "status": w.status, "reason": w.reason,
        "requester_id": w.requester_id, "requester_name": w.requester_name,
        "colleague_id": w.colleague_id, "colleague_name": w.colleague_name,
        "decided_by_name": w.decided_by_name, "decided_at": w.decided_at, "created_at": w.created_at,
        "shift": _shift_out(shift) if shift else None,
    }


# ------------------------------------------------------------------ rota

class ShiftCreate(BaseModel):
    user_id: str
    dates: list[str] = Field(min_length=1, max_length=31)
    shift_type: ShiftType
    start_time: Optional[str] = Field(None, pattern=TIME)
    end_time: Optional[str] = Field(None, pattern=TIME)
    ward: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = Field(None, max_length=1000)


class ShiftUpdate(BaseModel):
    status: Optional[Literal["Scheduled", "Cancelled"]] = None
    ward: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = Field(None, max_length=1000)
    start_time: Optional[str] = Field(None, pattern=TIME)
    end_time: Optional[str] = Field(None, pattern=TIME)


@router.get("/rota")
def rota(start: Optional[str] = None, days: int = Query(7, ge=1, le=31), db: Session = Depends(get_db),
         current_user: dict = Depends(require_permission("rota.read")), hospital_id: str = Depends(get_hospital_id)):
    first = parse_date(start, "start") or today()
    last = (date.fromisoformat(first) + timedelta(days=days - 1)).isoformat()
    shifts = db.query(Shift).filter(Shift.hospital_id == hospital_id, Shift.shift_date >= first,
                                    Shift.shift_date <= last, Shift.status != "Cancelled") \
        .order_by(Shift.shift_date, Shift.start_time, Shift.staff_name).all()
    leave = db.query(LeaveRequest).filter(LeaveRequest.hospital_id == hospital_id, LeaveRequest.status == "Approved",
                                          LeaveRequest.start_date <= last, LeaveRequest.end_date >= first).all()
    return {
        "start": first, "end": last,
        "shifts": [_shift_out(s) for s in shifts],
        "leave": [{"user_id": x.user_id, "staff_name": x.staff_name, "leave_type": x.leave_type,
                   "start_date": x.start_date, "end_date": x.end_date} for x in leave],
    }


@router.get("/rota/mine")
def my_rota(db: Session = Depends(get_db), current_user: dict = Depends(require_permission("rota.read")),
            hospital_id: str = Depends(get_hospital_id)):
    uid = current_user["user_id"]
    since = (date.fromisoformat(today()) - timedelta(days=1)).isoformat()
    shifts = db.query(Shift).filter(Shift.hospital_id == hospital_id, Shift.user_id == uid, Shift.shift_date >= since,
                                    Shift.status != "Cancelled").order_by(Shift.shift_date, Shift.start_time).limit(60).all()
    swaps = db.query(ShiftSwap).filter(ShiftSwap.hospital_id == hospital_id,
                                       or_(ShiftSwap.requester_id == uid, ShiftSwap.colleague_id == uid)) \
        .order_by(ShiftSwap.created_at.desc(), ShiftSwap.id.desc()).limit(30).all()
    by_id = {s.shift_id: s for s in db.query(Shift).filter(Shift.shift_id.in_([w.shift_id for w in swaps]))} if swaps else {}
    return {"shifts": [_shift_out(s) for s in shifts], "swaps": [_swap_out(w, by_id.get(w.shift_id)) for w in swaps]}


@router.post("/rota/shifts", status_code=status.HTTP_201_CREATED)
def add_shifts(payload: ShiftCreate, db: Session = Depends(get_db),
               current_user: dict = Depends(require_permission("rota.manage")), hospital_id: str = Depends(get_hospital_id)):
    person = staff_member(db, hospital_id, payload.user_id)
    if person.role == "ADMIN":
        raise HTTPException(status_code=422, detail="Shifts are for clinical and support staff")
    if payload.shift_type == "Custom" and not (payload.start_time and payload.end_time):
        raise HTTPException(status_code=422, detail="A custom shift needs a start and an end time")
    start_time, end_time = SHIFT_TIMES.get(payload.shift_type, (None, None))
    start_time, end_time = payload.start_time or start_time, payload.end_time or end_time
    days = sorted({parse_date(d, "dates") for d in payload.dates})
    for day in days:
        leave = _on_leave(db, hospital_id, person.user_id, day)
        if leave:
            raise _conflict(f"{display_name(person)} is on {leave.leave_type.lower()} leave on {day}")
        if db.query(Shift).filter(Shift.hospital_id == hospital_id, Shift.user_id == person.user_id,
                                  Shift.shift_date == day, Shift.shift_type == payload.shift_type,
                                  Shift.status != "Cancelled").first():
            raise _conflict(f"{display_name(person)} already has a {payload.shift_type.lower()} shift on {day}")
    author = display_name(me(db, current_user))
    created = []
    for day in days:
        s = Shift(shift_id=new_id("SHF"), hospital_id=hospital_id, user_id=person.user_id, staff_name=display_name(person),
                  staff_role=person.role, shift_date=day, shift_type=payload.shift_type, start_time=start_time,
                  end_time=end_time, ward=(payload.ward or "").strip() or None, notes=payload.notes, created_by_name=author)
        db.add(s)
        created.append(s)
    notify(db, hospital_id, [person.user_id], "rota", f"New shift{'s' if len(days) > 1 else ''} on the rota",
           f"{payload.shift_type} · {', '.join(days[:5])}{'…' if len(days) > 5 else ''}", "/rota")
    db.commit()
    AuditService.log_for_user(db, current_user, "ROTA_SHIFTS_ADDED", "/rota/shifts", "POST",
                              f"{len(days)} {payload.shift_type} shift(s) for {person.user_id}")
    return {"shifts": [_shift_out(s) for s in created]}


def _shift(db: Session, hospital_id: str, shift_id: str) -> Shift:
    s = db.query(Shift).filter(Shift.shift_id == shift_id, Shift.hospital_id == hospital_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Shift not found")
    return s


@router.put("/rota/shifts/{shift_id}")
def update_shift(shift_id: str, payload: ShiftUpdate, db: Session = Depends(get_db),
                 current_user: dict = Depends(require_permission("rota.manage")), hospital_id: str = Depends(get_hospital_id)):
    s = _shift(db, hospital_id, shift_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(s, field, value)
    if payload.status == "Cancelled":
        notify(db, hospital_id, [s.user_id], "rota", "A shift was cancelled", f"{s.shift_type} · {s.shift_date}", "/rota")
    db.commit()
    return _shift_out(s)


@router.delete("/rota/shifts/{shift_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_shift(shift_id: str, db: Session = Depends(get_db),
                 current_user: dict = Depends(require_permission("rota.manage")), hospital_id: str = Depends(get_hospital_id)):
    s = _shift(db, hospital_id, shift_id)
    if s.clock_in_at:
        raise _conflict("This shift was worked (clocked in); cancel it instead of deleting it")
    db.delete(s)
    db.commit()
    AuditService.log_for_user(db, current_user, "ROTA_SHIFT_DELETED", f"/rota/shifts/{shift_id}", "DELETE", shift_id)


@router.post("/rota/shifts/{shift_id}/clock-in")
def clock_in(shift_id: str, db: Session = Depends(get_db),
             current_user: dict = Depends(require_permission("rota.clock")), hospital_id: str = Depends(get_hospital_id)):
    s = _shift(db, hospital_id, shift_id)
    if s.user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="You can only clock in to your own shift")
    if s.clock_in_at:
        raise _conflict("You already clocked in to this shift")
    if s.status != "Scheduled":
        raise _conflict(f"This shift is {s.status.lower()}")
    start, end = _shift_window(s)
    now = _local_now()
    if now < start - timedelta(hours=1):
        raise _conflict(f"Too early: clock-in opens at {(start - timedelta(hours=1)):%H:%M} on {start:%Y-%m-%d}")
    if now > end:
        raise _conflict("This shift has ended")
    s.clock_in_at = utcnow()
    db.commit()
    return _shift_out(s)


@router.post("/rota/shifts/{shift_id}/clock-out")
def clock_out(shift_id: str, db: Session = Depends(get_db),
              current_user: dict = Depends(require_permission("rota.clock")), hospital_id: str = Depends(get_hospital_id)):
    s = _shift(db, hospital_id, shift_id)
    if s.user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="You can only clock out of your own shift")
    if not s.clock_in_at:
        raise _conflict("Clock in first")
    if s.clock_out_at:
        raise _conflict("You already clocked out")
    s.clock_out_at = utcnow()
    db.commit()
    return _shift_out(s)


@router.get("/rota/attendance")
def attendance(day: Optional[str] = Query(None, alias="date"), db: Session = Depends(get_db),
               current_user: dict = Depends(require_permission("rota.manage")), hospital_id: str = Depends(get_hospital_id)):
    d = parse_date(day, "date") or today()
    shifts = db.query(Shift).filter(Shift.hospital_id == hospital_id, Shift.shift_date == d,
                                    Shift.status != "Cancelled").order_by(Shift.start_time, Shift.staff_name).all()
    rows = [_shift_out(s) for s in shifts]
    return {"date": d, "shifts": rows, "summary": {
        "scheduled": sum(1 for r in rows if r["status"] == "Scheduled"),
        "clocked_in": sum(1 for r in rows if r["clock_in_at"]),
        "late": sum(1 for r in rows if r["late"]),
        "not_clocked_in": sum(1 for r in rows if r["not_clocked_in"]),
        "on_leave": sum(1 for r in rows if r["status"] == "On Leave"),
    }}


# ------------------------------------------------------------------ swaps

class SwapCreate(BaseModel):
    colleague_id: str
    reason: Optional[str] = Field(None, max_length=1000)


class SwapAnswer(BaseModel):
    accept: bool


@router.post("/rota/shifts/{shift_id}/swap", status_code=status.HTTP_201_CREATED)
def request_swap(shift_id: str, payload: SwapCreate, db: Session = Depends(get_db),
                 current_user: dict = Depends(require_permission("rota.swap.request")),
                 hospital_id: str = Depends(get_hospital_id)):
    s = _shift(db, hospital_id, shift_id)
    if s.user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="You can only offer your own shift")
    if s.status != "Scheduled" or s.clock_in_at:
        raise _conflict("Only a shift that has not started can be swapped")
    if s.shift_date < today():
        raise _conflict("This shift is in the past")
    if db.query(ShiftSwap).filter(ShiftSwap.shift_id == shift_id, ShiftSwap.status.in_(PENDING_SWAP)).first():
        raise _conflict("A swap for this shift is already waiting")
    colleague = staff_member(db, hospital_id, payload.colleague_id)
    if colleague.user_id == s.user_id or colleague.role == "ADMIN":
        raise HTTPException(status_code=422, detail="Choose a colleague")
    if _on_leave(db, hospital_id, colleague.user_id, s.shift_date):
        raise _conflict(f"{display_name(colleague)} is on leave that day")
    if db.query(Shift).filter(Shift.hospital_id == hospital_id, Shift.user_id == colleague.user_id,
                              Shift.shift_date == s.shift_date, Shift.status == "Scheduled").first():
        raise _conflict(f"{display_name(colleague)} already works that day")
    requester = me(db, current_user)
    swap = ShiftSwap(swap_id=new_id("SWP"), hospital_id=hospital_id, shift_id=shift_id, requester_id=requester.user_id,
                     requester_name=display_name(requester), colleague_id=colleague.user_id,
                     colleague_name=display_name(colleague), reason=payload.reason, status="Waiting for colleague")
    db.add(swap)
    notify(db, hospital_id, [colleague.user_id], "swap", f"{display_name(requester)} asks you to take a shift",
           f"{s.shift_type} · {s.shift_date} {s.start_time}–{s.end_time}", "/rota")
    db.commit()
    return _swap_out(swap, s)


def _swap(db: Session, hospital_id: str, swap_id: str) -> ShiftSwap:
    w = db.query(ShiftSwap).filter(ShiftSwap.swap_id == swap_id, ShiftSwap.hospital_id == hospital_id).first()
    if not w:
        raise HTTPException(status_code=404, detail="Swap request not found")
    return w


@router.post("/rota/swaps/{swap_id}/respond")
def respond_to_swap(swap_id: str, payload: SwapAnswer, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission("rota.swap.request")),
                    hospital_id: str = Depends(get_hospital_id)):
    w = _swap(db, hospital_id, swap_id)
    if w.colleague_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="This request is for someone else")
    if w.status != "Waiting for colleague":
        raise _conflict(f"This request is {w.status.lower()}")
    s = _shift(db, hospital_id, w.shift_id)
    if payload.accept:
        w.status = "Waiting for approval"
        notify(db, hospital_id, admin_ids(db, hospital_id), "swap", "A shift swap needs your approval",
               f"{w.requester_name} → {w.colleague_name} · {s.shift_type} {s.shift_date}", "/rota")
    else:
        w.status = "Declined"
        notify(db, hospital_id, [w.requester_id], "swap", f"{w.colleague_name} cannot take your shift",
               f"{s.shift_type} · {s.shift_date}", "/rota")
    db.commit()
    return _swap_out(w, s)


@router.post("/rota/swaps/{swap_id}/cancel")
def cancel_swap(swap_id: str, db: Session = Depends(get_db),
                current_user: dict = Depends(require_permission("rota.swap.request")),
                hospital_id: str = Depends(get_hospital_id)):
    w = _swap(db, hospital_id, swap_id)
    if w.requester_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Only the person who asked can cancel")
    if w.status not in PENDING_SWAP:
        raise _conflict(f"This request is {w.status.lower()}")
    w.status = "Cancelled"
    db.commit()
    return _swap_out(w, _shift(db, hospital_id, w.shift_id))


@router.get("/rota/swaps")
def swaps_to_decide(db: Session = Depends(get_db), current_user: dict = Depends(require_permission("rota.manage")),
                    hospital_id: str = Depends(get_hospital_id)):
    items = db.query(ShiftSwap).filter(ShiftSwap.hospital_id == hospital_id).order_by(
        (ShiftSwap.status == "Waiting for approval").desc(), ShiftSwap.created_at.desc(), ShiftSwap.id.desc()).limit(100).all()
    by_id = {s.shift_id: s for s in db.query(Shift).filter(Shift.shift_id.in_([w.shift_id for w in items]))} if items else {}
    return {"swaps": [_swap_out(w, by_id.get(w.shift_id)) for w in items]}


class SwapDecision(BaseModel):
    approve: bool


@router.post("/rota/swaps/{swap_id}/decide")
def decide_swap(swap_id: str, payload: SwapDecision, db: Session = Depends(get_db),
                current_user: dict = Depends(require_permission("rota.manage")), hospital_id: str = Depends(get_hospital_id)):
    w = _swap(db, hospital_id, swap_id)
    if w.status != "Waiting for approval":
        raise _conflict(f"This request is {w.status.lower()}")
    s = _shift(db, hospital_id, w.shift_id)
    w.decided_by_name = display_name(me(db, current_user))
    w.decided_at = utcnow()
    if payload.approve:
        colleague = staff_member(db, hospital_id, w.colleague_id)
        if s.status != "Scheduled" or s.clock_in_at:
            raise _conflict("The shift has started or changed; the swap can no longer be made")
        s.user_id, s.staff_name, s.staff_role = colleague.user_id, display_name(colleague), colleague.role
        w.status = "Approved"
        title = "Shift swap approved"
    else:
        w.status = "Rejected"
        title = "Shift swap not approved"
    notify(db, hospital_id, [w.requester_id, w.colleague_id], "swap", title,
           f"{s.shift_type} · {s.shift_date}: {w.requester_name} → {w.colleague_name}", "/rota")
    db.commit()
    AuditService.log_for_user(db, current_user, "ROTA_SWAP_DECIDED", f"/rota/swaps/{swap_id}/decide", "POST",
                              f"{swap_id} {w.status}")
    return _swap_out(w, s)


# ------------------------------------------------------------------ leave

class LeaveCreate(BaseModel):
    leave_type: LeaveType
    start_date: str
    end_date: str
    reason: Optional[str] = Field(None, max_length=2000)


class LeaveDecision(BaseModel):
    approve: bool
    note: Optional[str] = Field(None, max_length=1000)


def _leave_out(x: LeaveRequest, shifts_affected: Optional[int] = None) -> dict:
    out = {"leave_id": x.leave_id, "user_id": x.user_id, "staff_name": x.staff_name, "staff_role": x.staff_role,
           "leave_type": x.leave_type, "start_date": x.start_date, "end_date": x.end_date, "reason": x.reason,
           "status": x.status, "decided_by_name": x.decided_by_name, "decided_at": x.decided_at,
           "decision_note": x.decision_note, "created_at": x.created_at,
           "days": (date.fromisoformat(x.end_date) - date.fromisoformat(x.start_date)).days + 1}
    if shifts_affected is not None:
        out["shifts_affected"] = shifts_affected
    return out


def _overlapping_shifts(db: Session, x: LeaveRequest, statuses: tuple[str, ...]):
    return db.query(Shift).filter(Shift.hospital_id == x.hospital_id, Shift.user_id == x.user_id,
                                  Shift.shift_date >= x.start_date, Shift.shift_date <= x.end_date,
                                  Shift.status.in_(statuses))


@router.post("/leave", status_code=status.HTTP_201_CREATED)
def request_leave(payload: LeaveCreate, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission("leave.request")), hospital_id: str = Depends(get_hospital_id)):
    start, end = parse_date(payload.start_date, "Start date"), parse_date(payload.end_date, "End date")
    if not start or not end:
        raise HTTPException(status_code=422, detail="Give the first and the last day of leave")
    if end < start:
        raise HTTPException(status_code=422, detail="The last day is before the first day")
    if (date.fromisoformat(end) - date.fromisoformat(start)).days > 365:
        raise HTTPException(status_code=422, detail="Leave can be at most one year")
    person = me(db, current_user)
    if db.query(LeaveRequest).filter(LeaveRequest.hospital_id == hospital_id, LeaveRequest.user_id == person.user_id,
                                     LeaveRequest.status.in_(("Pending", "Approved")),
                                     LeaveRequest.start_date <= end, LeaveRequest.end_date >= start).first():
        raise _conflict("You already asked for leave on some of these days")
    x = LeaveRequest(leave_id=new_id("LVE"), hospital_id=hospital_id, user_id=person.user_id,
                     staff_name=display_name(person), staff_role=person.role, leave_type=payload.leave_type,
                     start_date=start, end_date=end, reason=payload.reason, status="Pending")
    db.add(x)
    notify(db, hospital_id, admin_ids(db, hospital_id), "leave", f"Leave request from {display_name(person)}",
           f"{payload.leave_type} · {start} to {end}", "/leave")
    db.commit()
    return _leave_out(x, _overlapping_shifts(db, x, ("Scheduled",)).count())


@router.get("/leave/mine")
def my_leave(db: Session = Depends(get_db), current_user: dict = Depends(require_permission("leave.request")),
             hospital_id: str = Depends(get_hospital_id)):
    items = db.query(LeaveRequest).filter(LeaveRequest.hospital_id == hospital_id,
                                          LeaveRequest.user_id == current_user["user_id"]) \
        .order_by(LeaveRequest.start_date.desc(), LeaveRequest.id.desc()).limit(100).all()
    return {"leave": [_leave_out(x) for x in items]}


@router.get("/leave")
def all_leave(status_filter: Optional[str] = Query(None, alias="status"), db: Session = Depends(get_db),
              current_user: dict = Depends(require_permission("leave.manage")), hospital_id: str = Depends(get_hospital_id)):
    q = db.query(LeaveRequest).filter(LeaveRequest.hospital_id == hospital_id)
    if status_filter:
        q = q.filter(LeaveRequest.status == status_filter)
    items = q.order_by((LeaveRequest.status == "Pending").desc(), LeaveRequest.start_date.desc(),
                       LeaveRequest.id.desc()).limit(200).all()
    return {"leave": [_leave_out(x, _overlapping_shifts(db, x, ("Scheduled",)).count() if x.status == "Pending" else None)
                      for x in items],
            "pending": db.query(LeaveRequest).filter(LeaveRequest.hospital_id == hospital_id,
                                                     LeaveRequest.status == "Pending").count()}


def _leave(db: Session, hospital_id: str, leave_id: str) -> LeaveRequest:
    x = db.query(LeaveRequest).filter(LeaveRequest.leave_id == leave_id, LeaveRequest.hospital_id == hospital_id).first()
    if not x:
        raise HTTPException(status_code=404, detail="Leave request not found")
    return x


@router.post("/leave/{leave_id}/decide")
def decide_leave(leave_id: str, payload: LeaveDecision, db: Session = Depends(get_db),
                 current_user: dict = Depends(require_permission("leave.manage")), hospital_id: str = Depends(get_hospital_id)):
    x = _leave(db, hospital_id, leave_id)
    if x.status != "Pending":
        raise _conflict(f"This request is already {x.status.lower()}")
    x.status = "Approved" if payload.approve else "Rejected"
    x.decided_by_name = display_name(me(db, current_user))
    x.decided_at = utcnow()
    x.decision_note = payload.note
    released = 0
    if payload.approve:
        # The rota updates itself: the person's shifts in the leave period are marked "On Leave".
        for s in _overlapping_shifts(db, x, ("Scheduled",)):
            if not s.clock_in_at:
                s.status = "On Leave"
                released += 1
    body = f"{x.leave_type} · {x.start_date} to {x.end_date}"
    if released:
        body += f" · {released} shift{'s' if released > 1 else ''} taken off the rota"
    notify(db, hospital_id, [x.user_id], "leave", f"Leave {x.status.lower()}", body, "/leave")
    db.commit()
    AuditService.log_for_user(db, current_user, "LEAVE_DECIDED", f"/leave/{leave_id}/decide", "POST",
                              f"{leave_id} {x.status}; {released} shift(s) released")
    return _leave_out(x, released)


@router.post("/leave/{leave_id}/cancel")
def cancel_leave(leave_id: str, db: Session = Depends(get_db),
                 current_user: dict = Depends(require_permission("leave.request")), hospital_id: str = Depends(get_hospital_id)):
    x = _leave(db, hospital_id, leave_id)
    if x.user_id != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="This is someone else's request")
    if x.status not in ("Pending", "Approved") or (x.status == "Approved" and x.start_date <= today()):
        raise _conflict("Only a pending request, or approved leave that has not started, can be cancelled")
    restored = 0
    if x.status == "Approved":
        for s in _overlapping_shifts(db, x, ("On Leave",)):
            s.status = "Scheduled"
            restored += 1
        notify(db, hospital_id, admin_ids(db, hospital_id), "leave", f"{x.staff_name} cancelled approved leave",
               f"{x.start_date} to {x.end_date} · {restored} shift(s) back on the rota", "/leave")
    x.status = "Cancelled"
    db.commit()
    return _leave_out(x, restored)


# ------------------------------------------------------------------ announcements

class AnnouncementCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=3, max_length=10000)
    audience: list[str] = Field(default_factory=list)     # roles; empty = all staff
    priority: Literal["Normal", "Important", "Urgent"] = "Normal"
    expires_on: Optional[str] = None


def _audience(a: Announcement) -> list[str]:
    return [] if a.audience == "ALL" else [r for r in a.audience.split(",") if r]


def _audience_users(db: Session, hospital_id: str, a: Announcement) -> list[User]:
    roles = _audience(a) or sorted(STAFF_ROLES)
    return db.query(User).filter(User.hospital_id == hospital_id, User.is_active.is_(True), User.role.in_(roles)).all()


@router.get("/announcements")
def announcements(db: Session = Depends(get_db), current_user: dict = Depends(require_permission("announcement.read")),
                  hospital_id: str = Depends(get_hospital_id)):
    role, uid = current_user.get("role"), current_user["user_id"]
    manage = role == "ADMIN"
    items = db.query(Announcement).filter(Announcement.hospital_id == hospital_id) \
        .order_by(Announcement.created_at.desc(), Announcement.id.desc()).limit(100).all()
    read = {r.announcement_id: r.read_at for r in db.query(AnnouncementRead).filter(
        AnnouncementRead.hospital_id == hospital_id, AnnouncementRead.user_id == uid)}
    out = []
    for a in items:
        aud = _audience(a)
        if not manage and ((aud and role not in aud) or (a.expires_on and a.expires_on < today())):
            continue
        row = {"announcement_id": a.announcement_id, "title": a.title, "body": a.body, "audience": aud,
               "priority": a.priority, "created_by_name": a.created_by_name, "created_at": a.created_at,
               "expires_on": a.expires_on, "read_at": read.get(a.announcement_id)}
        if manage:
            people = _audience_users(db, hospital_id, a)
            ids = [p.user_id for p in people]
            row["read_count"] = db.query(AnnouncementRead).filter(
                AnnouncementRead.announcement_id == a.announcement_id, AnnouncementRead.user_id.in_(ids)).count() if ids else 0
            row["audience_count"] = len(ids)
        out.append(row)
    return {"announcements": out, "unread": sum(1 for r in out if not r["read_at"]) if not manage else 0}


@router.post("/announcements", status_code=status.HTTP_201_CREATED)
def announce(payload: AnnouncementCreate, db: Session = Depends(get_db),
             current_user: dict = Depends(require_permission("announcement.manage")), hospital_id: str = Depends(get_hospital_id)):
    bad = [r for r in payload.audience if r not in STAFF_ROLES]
    if bad:
        raise HTTPException(status_code=422, detail=f"Unknown role: {', '.join(bad)}")
    a = Announcement(announcement_id=new_id("ANN"), hospital_id=hospital_id, title=payload.title.strip(),
                     body=payload.body.strip(), audience=",".join(sorted(set(payload.audience))) or "ALL",
                     priority=payload.priority, created_by_name=display_name(me(db, current_user)),
                     expires_on=parse_date(payload.expires_on, "Expires on"))
    db.add(a)
    db.flush()
    notify(db, hospital_id, [u.user_id for u in _audience_users(db, hospital_id, a)], "announcement",
           f"{'Urgent: ' if a.priority == 'Urgent' else ''}{a.title}", a.created_by_name, "/announcements",
           dedupe=f"ann:{a.announcement_id}")
    db.commit()
    AuditService.log_for_user(db, current_user, "ANNOUNCEMENT_SENT", "/announcements", "POST", a.announcement_id)
    return {"announcement_id": a.announcement_id}


@router.post("/announcements/{announcement_id}/read")
def mark_read(announcement_id: str, db: Session = Depends(get_db),
              current_user: dict = Depends(require_permission("announcement.read")), hospital_id: str = Depends(get_hospital_id)):
    a = db.query(Announcement).filter(Announcement.announcement_id == announcement_id,
                                      Announcement.hospital_id == hospital_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found")
    uid = current_user["user_id"]
    row = db.query(AnnouncementRead).filter(AnnouncementRead.announcement_id == announcement_id,
                                            AnnouncementRead.user_id == uid).first()
    if not row:
        row = AnnouncementRead(hospital_id=hospital_id, announcement_id=announcement_id, user_id=uid, read_at=utcnow())
        db.add(row)
        db.commit()
    return {"read_at": row.read_at}


@router.get("/announcements/{announcement_id}/receipts")
def receipts(announcement_id: str, db: Session = Depends(get_db),
             current_user: dict = Depends(require_permission("announcement.manage")), hospital_id: str = Depends(get_hospital_id)):
    a = db.query(Announcement).filter(Announcement.announcement_id == announcement_id,
                                      Announcement.hospital_id == hospital_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found")
    reads = {r.user_id: r.read_at for r in db.query(AnnouncementRead).filter(AnnouncementRead.announcement_id == announcement_id)}
    people = sorted(_audience_users(db, hospital_id, a), key=lambda u: (u.role or "", display_name(u).lower()))
    rows = [{"user_id": u.user_id, "name": display_name(u), "role": u.role, "read_at": reads.get(u.user_id)} for u in people]
    return {"title": a.title, "read": [r for r in rows if r["read_at"]], "not_read": [r for r in rows if not r["read_at"]]}


@router.delete("/announcements/{announcement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_announcement(announcement_id: str, db: Session = Depends(get_db),
                        current_user: dict = Depends(require_permission("announcement.manage")),
                        hospital_id: str = Depends(get_hospital_id)):
    a = db.query(Announcement).filter(Announcement.announcement_id == announcement_id,
                                      Announcement.hospital_id == hospital_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found")
    db.query(AnnouncementRead).filter(AnnouncementRead.announcement_id == announcement_id).delete()
    db.delete(a)
    db.commit()


# ------------------------------------------------------------------ licences and training

CredentialKind = Literal["Licence", "Registration", "Training", "Certificate"]


class CredentialIn(BaseModel):
    user_id: str
    kind: CredentialKind
    name: str = Field(min_length=2, max_length=200)
    number: Optional[str] = Field(None, max_length=100)
    issuer: Optional[str] = Field(None, max_length=200)
    issued_on: Optional[str] = None
    expires_on: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=2000)


def _credential_out(c: StaffCredential) -> dict:
    days_left = (date.fromisoformat(c.expires_on) - date.fromisoformat(today())).days if c.expires_on else None
    if days_left is None:
        state = "No expiry"
    elif days_left < 0:
        state = "Expired"
    elif days_left <= settings.CREDENTIAL_ALERT_DAYS:
        state = "Expires soon"
    else:
        state = "Valid"
    return {"credential_id": c.credential_id, "user_id": c.user_id, "staff_name": c.staff_name, "kind": c.kind,
            "name": c.name, "number": c.number, "issuer": c.issuer, "issued_on": c.issued_on,
            "expires_on": c.expires_on, "notes": c.notes, "days_left": days_left, "state": state}


def _credential_order(c: dict):
    return ({"Expired": 0, "Expires soon": 1, "Valid": 2, "No expiry": 3}[c["state"]], c["days_left"] or 0)


@router.get("/credentials/mine")
def my_credentials(db: Session = Depends(get_db), current_user: dict = Depends(require_permission("credential.read.own")),
                   hospital_id: str = Depends(get_hospital_id)):
    items = db.query(StaffCredential).filter(StaffCredential.hospital_id == hospital_id,
                                             StaffCredential.user_id == current_user["user_id"]).all()
    return {"credentials": sorted((_credential_out(c) for c in items), key=_credential_order)}


@router.get("/credentials")
def all_credentials(user_id: Optional[str] = None, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission("credential.manage")),
                    hospital_id: str = Depends(get_hospital_id)):
    q = db.query(StaffCredential).filter(StaffCredential.hospital_id == hospital_id)
    if user_id:
        q = q.filter(StaffCredential.user_id == user_id)
    rows = sorted((_credential_out(c) for c in q.all()), key=_credential_order)
    return {"credentials": rows, "summary": {s: sum(1 for r in rows if r["state"] == s)
                                             for s in ("Expired", "Expires soon", "Valid", "No expiry")},
            "alert_days": settings.CREDENTIAL_ALERT_DAYS}


def _credential_fields(payload: CredentialIn) -> dict:
    issued, expires = parse_date(payload.issued_on, "Issued on"), parse_date(payload.expires_on, "Expires on")
    if issued and expires and expires < issued:
        raise HTTPException(status_code=422, detail="Expires on: must be after the issue date")
    return {"kind": payload.kind, "name": payload.name.strip(), "number": payload.number, "issuer": payload.issuer,
            "issued_on": issued, "expires_on": expires, "notes": payload.notes}


@router.post("/credentials", status_code=status.HTTP_201_CREATED)
def add_credential(payload: CredentialIn, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission("credential.manage")),
                   hospital_id: str = Depends(get_hospital_id)):
    person = staff_member(db, hospital_id, payload.user_id)
    c = StaffCredential(credential_id=new_id("CRD"), hospital_id=hospital_id, user_id=person.user_id,
                        staff_name=display_name(person), **_credential_fields(payload))
    db.add(c)
    db.commit()
    AuditService.log_for_user(db, current_user, "CREDENTIAL_ADDED", "/credentials", "POST",
                              f"{c.credential_id} for {person.user_id}")
    return _credential_out(c)


def _staff_card(db: Session, person: User) -> dict:
    dept = (db.query(Department).filter(Department.department_id == person.department_id).first()
            if person.department_id else None)
    return {"name": display_name(person), "role": person.role, "user_id": person.user_id,
            "department": dept.name if dept else None, "phone": person.phone, "email": person.email}


def _pdf(content: bytes, filename: str) -> Response:
    return Response(content=content, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})


def _credentials_record_pdf(db: Session, current_user: dict, hospital_id: str, person: User) -> Response:
    hospital = db.query(Hospital).filter(Hospital.hospital_id == hospital_id).first()
    items = db.query(StaffCredential).filter(StaffCredential.hospital_id == hospital_id,
                                             StaffCredential.user_id == person.user_id).all()
    pdf = build_credentials_record(
        hospital_name=hospital.name if hospital else "Hospital", hospital_address=hospital.address if hospital else None,
        staff=_staff_card(db, person), credentials=sorted((_credential_out(c) for c in items), key=_credential_order),
        prepared_by=display_name(me(db, current_user)))
    AuditService.log_for_user(db, current_user, "CREDENTIALS_PDF", "/credentials", "GET", person.user_id)
    return _pdf(pdf, f"{person.user_id}-licences-and-training.pdf")


@router.get("/credentials/mine/pdf")
def my_credentials_pdf(db: Session = Depends(get_db),
                       current_user: dict = Depends(require_permission("credential.read.own")),
                       hospital_id: str = Depends(get_hospital_id)):
    """The signed-in staff member's own licences and training, as a PDF."""
    return _credentials_record_pdf(db, current_user, hospital_id, me(db, current_user))


@router.get("/credentials/staff/{user_id}/pdf")
def staff_credentials_pdf(user_id: str, db: Session = Depends(get_db),
                          current_user: dict = Depends(require_permission("credential.manage")),
                          hospital_id: str = Depends(get_hospital_id)):
    """Any staff member's licences and training, as a PDF (administrator)."""
    return _credentials_record_pdf(db, current_user, hospital_id, staff_member(db, hospital_id, user_id))


@router.get("/credentials/{credential_id}/pdf")
def credential_pdf(credential_id: str, db: Session = Depends(get_db),
                   current_user: dict = Depends(get_current_user),
                   hospital_id: str = Depends(get_hospital_id)):
    """One licence or training item as a one-page document: the holder's own, or any for an administrator."""
    role = current_user.get("role")
    if not has_permissions(role, "credential.read.own") and not has_permissions(role, "credential.manage"):
        raise HTTPException(status_code=403, detail="You do not have permission to perform this action")
    c = _credential(db, hospital_id, credential_id)
    if c.user_id != current_user["user_id"] and not has_permissions(role, "credential.manage"):
        raise HTTPException(status_code=404, detail="Record not found")
    person = db.query(User).filter(User.user_id == c.user_id).first()
    hospital = db.query(Hospital).filter(Hospital.hospital_id == hospital_id).first()
    staff = _staff_card(db, person) if person else {"name": c.staff_name, "role": None, "user_id": c.user_id}
    from app.api.training import certificate_for_pdf  # here: training imports this module's neighbours
    pdf = build_credential_document(
        hospital_name=hospital.name if hospital else "Hospital", hospital_address=hospital.address if hospital else None,
        staff=staff, credential=_credential_out(c), prepared_by=display_name(me(db, current_user)),
        issued_here=bool(getattr(c, "course_id", None)), certificate=certificate_for_pdf(db, c.credential_id))
    AuditService.log_for_user(db, current_user, "CREDENTIAL_PDF", "/credentials", "GET", c.credential_id)
    return _pdf(pdf, f"{c.credential_id}.pdf")


def _credential(db: Session, hospital_id: str, credential_id: str) -> StaffCredential:
    c = db.query(StaffCredential).filter(StaffCredential.credential_id == credential_id,
                                         StaffCredential.hospital_id == hospital_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Record not found")
    return c


@router.put("/credentials/{credential_id}")
def update_credential(credential_id: str, payload: CredentialIn, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_permission("credential.manage")),
                      hospital_id: str = Depends(get_hospital_id)):
    c = _credential(db, hospital_id, credential_id)
    for k, v in _credential_fields(payload).items():
        setattr(c, k, v)
    db.commit()
    return _credential_out(c)


@router.delete("/credentials/{credential_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_credential(credential_id: str, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_permission("credential.manage")),
                      hospital_id: str = Depends(get_hospital_id)):
    db.delete(_credential(db, hospital_id, credential_id))
    db.commit()


# ------------------------------------------------------------------ workload

@router.get("/workload")
def workload(db: Session = Depends(get_db), current_user: dict = Depends(require_permission("workload.read")),
             hospital_id: str = Depends(get_hospital_id)):
    staff = db.query(User).filter(User.hospital_id == hospital_id, User.is_active.is_(True), User.role != "ADMIN").all()
    active = db.query(Assignment).filter(Assignment.hospital_id == hospital_id,
                                         Assignment.status == AssignmentStatus.ACTIVE).all()
    patients: dict[str, set] = {}
    for a in active:
        for uid in {a.staff_id, a.assigning_doctor_id} - {None}:
            patients.setdefault(uid, set()).add(a.patient_id)
    start = datetime.combine(utcnow().date(), datetime.min.time())
    consults = dict(db.query(Consultation.doctor_id, func.count(Consultation.id)).filter(
        Consultation.hospital_id == hospital_id, Consultation.created_at >= start).group_by(Consultation.doctor_id).all())
    tasks = dict(db.query(Task.assignee_id, func.count(Task.id)).filter(
        Task.hospital_id == hospital_id, Task.status == "Open").group_by(Task.assignee_id).all())
    now_shifts = {}
    for s in db.query(Shift).filter(Shift.hospital_id == hospital_id, Shift.status == "Scheduled",
                                    Shift.shift_date >= (utcnow().date() - timedelta(days=1)).isoformat(),
                                    Shift.shift_date <= today()):
        out = _shift_out(s)
        if out["in_progress"]:
            now_shifts[s.user_id] = out
    rows = []
    for u in staff:
        shift = now_shifts.get(u.user_id)
        rows.append({
            "user_id": u.user_id, "name": display_name(u), "role": u.role, "is_triage_lead": bool(u.is_triage_lead),
            "patients": len(patients.get(u.user_id, ())), "consultations_today": consults.get(u.user_id, 0),
            "open_tasks": tasks.get(u.user_id, 0),
            "on_shift": bool(shift), "shift": f"{shift['shift_type']} {shift['start_time']}–{shift['end_time']}" if shift else None,
            "clocked_in": bool(shift and shift["clock_in_at"]),
        })
    rows.sort(key=lambda r: (-r["patients"], -r["open_tasks"], r["name"].lower()))
    loads = [r["patients"] for r in rows if r["role"] in ("DOCTOR", "NURSE") and r["on_shift"]]
    return {"staff": rows, "average_on_shift": round(sum(loads) / len(loads), 1) if loads else None}


class LeadFlag(BaseModel):
    is_triage_lead: bool


@router.put("/workload/staff/{user_id}/triage-lead")
def set_triage_lead(user_id: str, payload: LeadFlag, db: Session = Depends(get_db),
                    current_user: dict = Depends(require_permission("rota.manage")), hospital_id: str = Depends(get_hospital_id)):
    person = staff_member(db, hospital_id, user_id)
    if person.role != "TRIAGE":
        raise HTTPException(status_code=422, detail="Only a triage officer can be the triage lead")
    person.is_triage_lead = payload.is_triage_lead
    db.commit()
    return {"user_id": user_id, "is_triage_lead": person.is_triage_lead}
