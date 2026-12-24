"""Tasks ("Reassess bed 4 in 30 minutes") and each person's notifications."""
from datetime import datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_current_user, get_db, get_hospital_id, require_permission
from app.db.tenant import system_access
from app.models.push import PushSubscription
from app.services import push_service
from app.core.security import has_permissions
from app.models.operations import Notification, Task
from app.models.patient import Patient
from app.models.user import User
from app.services import notification_service
from app.services.ops_common import (can_see_patient, display_name, me, new_id, patient_label, require_patient,
                                     staff_member, utcnow)

router = APIRouter(tags=["operations: tasks"])


class TaskIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    kind: Literal["general", "reassess"] = "general"
    assignee_id: Optional[str] = None             # default: yourself
    patient_id: Optional[str] = None
    due_in_minutes: Optional[int] = Field(None, ge=0, le=60 * 24 * 14)
    due_at: Optional[datetime] = None


def _task_out(t: Task, patient: Optional[Patient], show_patient: bool) -> dict:
    now = utcnow()
    return {"task_id": t.task_id, "title": t.title, "kind": t.kind, "status": t.status,
            "assignee_id": t.assignee_id, "assignee_name": t.assignee_name, "created_by_name": t.created_by_name,
            "due_at": t.due_at, "overdue": t.status == "Open" and t.due_at < now,
            "minutes_left": int((t.due_at - now).total_seconds() // 60) if t.status == "Open" else None,
            "done_at": t.done_at, "done_by_name": t.done_by_name, "created_at": t.created_at,
            "patient_id": t.patient_id if show_patient else None,
            "patient_name": patient_label(patient) if (patient and show_patient) else None}


def _with_patients(db: Session, current_user: dict, tasks: list[Task]) -> list[dict]:
    pids = {t.patient_id for t in tasks if t.patient_id}
    people = {p.patient_id: p for p in db.query(Patient).filter(Patient.patient_id.in_(pids))} if pids else {}
    allowed = {pid: can_see_patient(db, current_user, p) for pid, p in people.items()}
    return [_task_out(t, people.get(t.patient_id), allowed.get(t.patient_id, False)) for t in tasks]


@router.get("/tasks")
def my_tasks(scope: Literal["mine", "created"] = "mine", db: Session = Depends(get_db),
             current_user: dict = Depends(require_permission("task.manage")), hospital_id: str = Depends(get_hospital_id)):
    uid = current_user["user_id"]
    who = Task.assignee_id == uid if scope == "mine" else Task.created_by_id == uid
    open_ = db.query(Task).filter(Task.hospital_id == hospital_id, who, Task.status == "Open") \
        .order_by(Task.due_at, Task.id).limit(200).all()
    recent = db.query(Task).filter(Task.hospital_id == hospital_id, who, Task.status != "Open",
                                   Task.created_at >= utcnow() - timedelta(days=1)) \
        .order_by(Task.done_at.desc(), Task.id.desc()).limit(50).all()
    return {"open": _with_patients(db, current_user, open_), "recent": _with_patients(db, current_user, recent)}


@router.get("/tasks/assignees")
def assignees(db: Session = Depends(get_db), current_user: dict = Depends(require_permission("task.assign")),
              hospital_id: str = Depends(get_hospital_id)):
    """Colleagues a task can be given to (active staff, not admins, not yourself)."""
    people = db.query(User).filter(User.hospital_id == hospital_id, User.is_active.is_(True),
                                   User.role != "ADMIN", User.user_id != current_user["user_id"]) \
        .order_by(User.full_name, User.username).limit(500).all()
    return {"staff": [{"user_id": u.user_id, "name": display_name(u), "role": u.role} for u in people]}


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
def add_task(payload: TaskIn, db: Session = Depends(get_db),
             current_user: dict = Depends(require_permission("task.manage")), hospital_id: str = Depends(get_hospital_id)):
    author = me(db, current_user)
    if payload.assignee_id and payload.assignee_id != author.user_id \
            and not has_permissions(current_user.get("role"), "task.assign"):
        raise HTTPException(status_code=403, detail="You can set tasks for yourself only")
    assignee = staff_member(db, hospital_id, payload.assignee_id) if payload.assignee_id else author
    patient = require_patient(db, current_user, hospital_id, payload.patient_id) if payload.patient_id else None
    if payload.due_at is not None:
        due = payload.due_at.replace(tzinfo=None) if payload.due_at.tzinfo is None else \
            (payload.due_at - payload.due_at.utcoffset()).replace(tzinfo=None)
    else:
        due = utcnow() + timedelta(minutes=payload.due_in_minutes or 0)
    t = Task(task_id=new_id("TSK"), hospital_id=hospital_id, title=payload.title.strip(), kind=payload.kind,
             patient_id=patient.patient_id if patient else None, assignee_id=assignee.user_id,
             assignee_name=display_name(assignee), created_by_id=author.user_id, created_by_name=display_name(author),
             due_at=due, status="Open")
    db.add(t)
    if assignee.user_id != author.user_id:
        notification_service.notify(db, hospital_id, [assignee.user_id], "task", f"New task: {t.title}",
                                    f"From {display_name(author)} · due {due:%H:%M}", "/tasks")
    db.commit()
    return _task_out(t, patient, True)


def _task(db: Session, hospital_id: str, task_id: str, current_user: dict) -> Task:
    t = db.query(Task).filter(Task.task_id == task_id, Task.hospital_id == hospital_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    if current_user["user_id"] not in (t.assignee_id, t.created_by_id):
        raise HTTPException(status_code=403, detail="This task is someone else's")
    if t.status != "Open":
        raise HTTPException(status_code=409, detail=f"This task is already {t.status.lower()}")
    return t


@router.post("/tasks/{task_id}/done")
def task_done(task_id: str, db: Session = Depends(get_db),
              current_user: dict = Depends(require_permission("task.manage")), hospital_id: str = Depends(get_hospital_id)):
    t = _task(db, hospital_id, task_id, current_user)
    t.status, t.done_at, t.done_by_name = "Done", utcnow(), display_name(me(db, current_user))
    db.commit()
    return _with_patients(db, current_user, [t])[0]


@router.post("/tasks/{task_id}/cancel")
def task_cancel(task_id: str, db: Session = Depends(get_db),
                current_user: dict = Depends(require_permission("task.manage")), hospital_id: str = Depends(get_hospital_id)):
    t = _task(db, hospital_id, task_id, current_user)
    t.status, t.done_at, t.done_by_name = "Cancelled", utcnow(), display_name(me(db, current_user))
    db.commit()
    return _with_patients(db, current_user, [t])[0]


# ------------------------------------------------------------------ notifications

def _notification_out(n: Notification) -> dict:
    return {"notification_id": n.notification_id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
            "created_at": n.created_at, "read_at": n.read_at}


# ------------------------------------------------------------------ alerts while the app is closed

@router.get("/push/config")
def push_config(current_user: dict = Depends(require_permission("notification.read"))):
    return {"enabled": push_service.enabled(), "public_key": settings.VAPID_PUBLIC_KEY or None}


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=20, max_length=200)
    auth: str = Field(min_length=8, max_length=100)


class PushSubscribeIn(BaseModel):
    endpoint: str = Field(min_length=20, max_length=2000)
    keys: PushKeys


@router.post("/push/subscribe", status_code=status.HTTP_201_CREATED)
def push_subscribe(payload: PushSubscribeIn, request: Request, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_permission("notification.read")),
                   hospital_id: str = Depends(get_hospital_id)):
    """This device receives this person's alerts while the app is closed."""
    if not payload.endpoint.startswith("https://"):
        raise HTTPException(status_code=422, detail="Not a push service address")
    key = push_service.endpoint_hash(payload.endpoint)
    # A device address belongs to one browser. If that browser was last registered in another
    # hospital, row-level security hides the old row: remove it (it only says where to send
    # alerts) so this hospital's row can take its place.
    with system_access(db):
        db.query(PushSubscription).filter(PushSubscription.endpoint_hash == key,
                                          PushSubscription.hospital_id != hospital_id).delete(synchronize_session=False)
    sub = db.query(PushSubscription).filter(PushSubscription.endpoint_hash == key).first()
    if not sub:
        sub = PushSubscription(hospital_id=hospital_id, endpoint_hash=key, endpoint=payload.endpoint,
                               user_id=current_user["user_id"], p256dh=payload.keys.p256dh, auth=payload.keys.auth)
        db.add(sub)
    sub.user_id, sub.p256dh, sub.auth = current_user["user_id"], payload.keys.p256dh, payload.keys.auth
    sub.user_agent = (request.headers.get("user-agent") or "")[:200] or None
    db.commit()
    return {"subscribed": True}


class PushUnsubscribeIn(BaseModel):
    endpoint: str = Field(min_length=20, max_length=2000)


@router.post("/push/unsubscribe")
def push_unsubscribe(payload: PushUnsubscribeIn, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_permission("notification.read")),
                     hospital_id: str = Depends(get_hospital_id)):
    db.query(PushSubscription).filter(PushSubscription.endpoint_hash == push_service.endpoint_hash(payload.endpoint),
                                      PushSubscription.user_id == current_user["user_id"]).delete()
    db.commit()
    return {"subscribed": False}


@router.get("/support")
def support(current_user: dict = Depends(get_current_user)):
    """Where staff get help (shown on the Help page)."""
    digits = "".join(ch for ch in settings.SUPPORT_WHATSAPP if ch.isdigit())
    return {"whatsapp": settings.SUPPORT_WHATSAPP or None, "whatsapp_link": f"https://wa.me/{digits}" if digits else None,
            "email": settings.SUPPORT_EMAIL or None}


@router.get("/notifications")
def notifications(since: Optional[datetime] = None, limit: int = Query(30, ge=1, le=100), db: Session = Depends(get_db),
                  current_user: dict = Depends(require_permission("notification.read")),
                  hospital_id: str = Depends(get_hospital_id)):
    """The bell. Also raises any time-based alerts that are due (see notification_service.sweep).
    With since=, only the newer ones: the app polls with it to show phone notifications."""
    notification_service.sweep(db, hospital_id)
    uid = current_user["user_id"]
    q = db.query(Notification).filter(Notification.hospital_id == hospital_id, Notification.user_id == uid)
    unread = q.filter(Notification.read_at.is_(None)).count()
    if since is not None:
        q = q.filter(Notification.created_at > since.replace(tzinfo=None))
    items = q.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit).all()
    return {"unread": unread, "notifications": [_notification_out(n) for n in items], "now": utcnow()}


@router.post("/notifications/{notification_id}/read")
def read_notification(notification_id: str, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_permission("notification.read")),
                      hospital_id: str = Depends(get_hospital_id)):
    n = db.query(Notification).filter(Notification.notification_id == notification_id,
                                      Notification.user_id == current_user["user_id"],
                                      Notification.hospital_id == hospital_id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    if not n.read_at:
        n.read_at = utcnow()
        db.commit()
    return _notification_out(n)


@router.post("/notifications/read-all")
def read_all(db: Session = Depends(get_db), current_user: dict = Depends(require_permission("notification.read")),
             hospital_id: str = Depends(get_hospital_id)):
    count = db.query(Notification).filter(Notification.user_id == current_user["user_id"],
                                          Notification.hospital_id == hospital_id,
                                          Notification.read_at.is_(None)).update({Notification.read_at: utcnow()})
    db.commit()
    return {"marked": count}
