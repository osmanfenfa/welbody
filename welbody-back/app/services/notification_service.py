"""Notifications: one message to one person, shown in the app (bell, phone notification).

Most are sent at the moment something happens (a lab result is ready, a swap is asked
for, leave is decided). Time-based ones (a task falling due, a patient waiting over two
hours, a licence about to expire, equipment due for service) are found by sweep(), which
runs when anyone in the hospital checks their notifications (every minute or so while
the app is open), so no separate scheduler is needed. dedupe_key makes each alert happen
once per person.

Messages carry no patient names and no results: a phone's lock screen can show them.
"""
import threading
import time
from datetime import date, timedelta
from typing import Iterable, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.operations import Equipment, Notification, StaffCredential, Task
from app.models.training import TrainingCourse, TrainingEnrolment
from app.models.appointment import Appointment, AppointmentStatus
from app.models.hospital import Hospital
from app.models.patient import Patient
from app.services import push_service, sms_service
from app.models.triage import Triage
from app.models.user import User
from app.services.ops_common import new_id, utcnow

WAITING_STATUSES = ("Awaiting Triage", "Triage in Progress", "Triage Completed", "Awaiting Consultation")
SWEEP_EVERY_SECONDS = 30

_last_sweep: dict[str, float] = {}
_lock = threading.Lock()


def notify(db: Session, hospital_id: str, user_ids: Iterable[Optional[str]], kind: str, title: str,
           body: Optional[str] = None, link: Optional[str] = None, dedupe: Optional[str] = None) -> int:
    """Add a notification for each person (not committed). Returns how many were added."""
    ids = list(dict.fromkeys(u for u in user_ids if u))
    if not ids:
        return 0
    if dedupe:
        already = {u for (u,) in db.query(Notification.user_id).filter(
            Notification.dedupe_key == dedupe, Notification.user_id.in_(ids))}
        ids = [u for u in ids if u not in already]
    for uid in ids:
        db.add(Notification(notification_id=new_id("NTF"), hospital_id=hospital_id, user_id=uid, kind=kind,
                            title=title[:200], body=body, link=link, dedupe_key=dedupe))
    push_service.queue(db, hospital_id, ids, title[:200], body, link)
    return len(ids)


def active_staff(db: Session, hospital_id: str, roles: Optional[Iterable[str]] = None) -> list[User]:
    q = db.query(User).filter(User.hospital_id == hospital_id, User.is_active.is_(True))
    if roles is not None:
        q = q.filter(User.role.in_(list(roles)))
    return q.all()


def admin_ids(db: Session, hospital_id: str) -> list[str]:
    return [u.user_id for u in active_staff(db, hospital_id, ["ADMIN"])]


def triage_leads(db: Session, hospital_id: str) -> list[str]:
    """The triage leads; if the admin has named none, every triage officer."""
    triage = active_staff(db, hospital_id, ["TRIAGE"])
    leads = [u.user_id for u in triage if u.is_triage_lead]
    return leads or [u.user_id for u in triage]


def reset() -> None:
    with _lock:
        _last_sweep.clear()


def sweep(db: Session, hospital_id: str) -> None:
    """Raise the time-based alerts that are due. Cheap, and throttled per hospital."""
    now_s = time.monotonic()
    with _lock:
        if settings.ENVIRONMENT != "test" and now_s - _last_sweep.get(hospital_id, -1e9) < SWEEP_EVERY_SECONDS:
            return
        _last_sweep[hospital_id] = now_s
    now = utcnow()
    added = 0

    # Tasks that have fallen due.
    for task in db.query(Task).filter(Task.hospital_id == hospital_id, Task.status == "Open", Task.due_at <= now,
                                      Task.due_at >= now - timedelta(days=2)):
        link = f"/patients/{task.patient_id}" if task.patient_id else "/tasks"
        added += notify(db, hospital_id, [task.assignee_id], "task_due", f"Due now: {task.title}",
                        f"Set by {task.created_by_name}" if task.created_by_name else None, link,
                        dedupe=f"task:{task.task_id}")

    # Patients waiting too long (only visits from the last day: older ones are a data problem).
    limit = now - timedelta(minutes=settings.WAIT_ALERT_MINUTES)
    waiting = db.query(Triage).filter(
        Triage.hospital_id == hospital_id, Triage.status.in_(WAITING_STATUSES),
        Triage.created_at <= limit, Triage.created_at >= now - timedelta(days=1)).all()
    if waiting:
        leads = triage_leads(db, hospital_id)
        hours = settings.WAIT_ALERT_MINUTES // 60
        span = f"{hours} hours" if settings.WAIT_ALERT_MINUTES % 60 == 0 and hours > 1 else f"{settings.WAIT_ALERT_MINUTES} minutes"
        for visit in waiting:
            added += notify(db, hospital_id, leads, "long_wait", f"Patient waiting over {span}",
                            f"{visit.encounter_number or visit.triage_id} · {visit.category or 'not yet triaged'} · "
                            f"{visit.status} since {visit.created_at:%H:%M}",
                            f"/patients/{visit.patient_id}", dedupe=f"wait:{visit.triage_id}")

    # Licences and training about to expire (or expired), to the person and the admins.
    horizon = (date.fromisoformat(now.date().isoformat()) + timedelta(days=settings.CREDENTIAL_ALERT_DAYS)).isoformat()
    today = now.date().isoformat()
    creds = db.query(StaffCredential).filter(StaffCredential.hospital_id == hospital_id,
                                             StaffCredential.expires_on.isnot(None),
                                             StaffCredential.expires_on <= horizon).all()
    if creds:
        admins = admin_ids(db, hospital_id)
        for c in creds:
            expired = c.expires_on < today
            title = f"{'Expired' if expired else 'Expires soon'}: {c.name}"
            body = f"{c.staff_name} · {'expired' if expired else 'expires'} {c.expires_on}"
            window = "expired" if expired else "soon"
            added += notify(db, hospital_id, [c.user_id], "credential", title, body, "/credentials",
                            dedupe=f"cred:{c.credential_id}:{c.expires_on}:{window}")
            added += notify(db, hospital_id, admins, "credential", title, body, "/credentials",
                            dedupe=f"cred:{c.credential_id}:{c.expires_on}:{window}")

    # Training due within a few days, or overdue: a reminder to the person.
    remind_by = (now.date() + timedelta(days=settings.TRAINING_REMIND_DAYS)).isoformat()
    open_training = db.query(TrainingEnrolment, TrainingCourse.title).join(
        TrainingCourse, TrainingCourse.course_id == TrainingEnrolment.course_id).filter(
        TrainingEnrolment.hospital_id == hospital_id, TrainingEnrolment.status.in_(("Enrolled", "In progress")),
        TrainingEnrolment.due_on.isnot(None), TrainingEnrolment.due_on <= remind_by,
        TrainingCourse.status == "Published").all()
    for e, title in open_training:
        overdue = e.due_on < today
        added += notify(db, hospital_id, [e.user_id], "training",
                        f"{'Training overdue' if overdue else 'Training due soon'}: {title}",
                        f"{'Was due' if overdue else 'Due'} {e.due_on}", f"/training/{e.course_id}",
                        dedupe=f"train:{e.enrolment_id}:{'overdue' if overdue else 'soon'}")

    # Appointment reminders to patients by SMS (once each), when SMS is set up.
    if settings.APPOINTMENT_REMINDER_HOURS > 0 and sms_service.enabled():
        soon = now + timedelta(hours=settings.APPOINTMENT_REMINDER_HOURS)
        upcoming = db.query(Appointment).filter(
            Appointment.hospital_id == hospital_id, Appointment.scheduled_date > now,
            Appointment.scheduled_date <= soon,
            Appointment.status.in_([AppointmentStatus.SCHEDULED, AppointmentStatus.CONFIRMED])).all()
        if upcoming:
            hospital = db.query(Hospital).filter(Hospital.hospital_id == hospital_id).first()
            name = hospital.name if hospital else "the hospital"
            phones = {p.patient_id: p.phone for p in db.query(Patient.patient_id, Patient.phone).filter(
                Patient.patient_id.in_([a.patient_id for a in upcoming]))}
            for a in upcoming:
                at = a.scheduled_date + timedelta(minutes=settings.LOCAL_UTC_OFFSET_MINUTES)
                if sms_service.queue(db, hospital_id, phones.get(a.patient_id),
                                     f"Reminder: you have an appointment at {name} on {at:%d %b} at {at:%H:%M}. "
                                     f"Please bring your patient card.", "appointment_reminder",
                                     dedupe=f"appt:{a.appointment_id}:{a.scheduled_date:%Y%m%d%H%M}"):
                    added += 1

    # Equipment due for service within a week.
    week = (now.date() + timedelta(days=7)).isoformat()
    due = db.query(Equipment).filter(Equipment.hospital_id == hospital_id, Equipment.next_service_date.isnot(None),
                                     Equipment.next_service_date <= week).all()
    if due:
        admins = admin_ids(db, hospital_id)
        for e in due:
            overdue = e.next_service_date < today
            added += notify(db, hospital_id, admins, "equipment",
                            f"{'Service overdue' if overdue else 'Service due'}: {e.name}",
                            f"{e.location or 'No location'} · due {e.next_service_date}", "/equipment",
                            dedupe=f"equip:{e.equipment_id}:{e.next_service_date}")
    if added:
        db.commit()
