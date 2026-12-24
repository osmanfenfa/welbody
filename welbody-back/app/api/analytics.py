"""Admin insight into the hospital: activity, workload, throughput and stock, as aggregates."""
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Iterable

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.core.security import normalize_role
from app.models.appointment import Appointment, AppointmentStatus
from app.models.assignment import Assignment, AssignmentStatus
from app.models.consultation import Consultation
from app.models.department import Department
from app.models.drug import Drug
from app.models.feedback import Feedback
from app.models.hospital import Hospital
from app.models.lab import LabRequest, LabResult
from app.models.patient import Patient
from app.models.prescription import Prescription
from app.models.triage import Triage
from app.models.user import User
from app.services import export_service, monitor_service
from app.services.audit_service import AuditService

router = APIRouter(prefix="/admin", tags=["admin"])


def _value(v):
    return getattr(v, "value", v)


def _daily(dates: Iterable[datetime], start: date, days: int) -> list[dict]:
    counts = Counter(d.date() for d in dates if d)
    return [{"date": (start + timedelta(days=i)).isoformat(), "count": counts.get(start + timedelta(days=i), 0)}
            for i in range(days)]


def _top(values: Iterable[str], n: int = 8) -> list[dict]:
    counts: Counter = Counter()
    labels: dict = {}
    for v in values:
        if not v or not v.strip():
            continue
        key = " ".join(v.strip().lower().split())
        counts[key] += 1
        labels.setdefault(key, v.strip())
    return [{"label": labels[k], "count": c} for k, c in counts.most_common(n)]


@router.get("/analytics")
def hospital_analytics(
    days: int = Query(30, ge=7, le=365),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.analytics.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    now = datetime.utcnow()
    start_day = (now - timedelta(days=days - 1)).date()
    since = datetime.combine(start_day, datetime.min.time())
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    def scoped(model):
        return db.query(model).filter(model.hospital_id == hospital_id)

    def dates(column, model):
        return [r[0] for r in db.query(column).filter(model.hospital_id == hospital_id, column >= since)]

    # People
    staff = scoped(User).filter(User.is_active == True).all()  # noqa: E712
    staff_by_role = Counter(normalize_role(u.role) for u in staff)
    patients_total = scoped(Patient).count()
    patient_dates = dates(Patient.created_at, Patient)

    # Appointments in the period
    appts = db.query(Appointment.status, Appointment.scheduled_date).filter(
        Appointment.hospital_id == hospital_id, Appointment.scheduled_date >= since).all()
    appt_status = Counter(_value(s) for s, _ in appts)
    finished = appt_status.get("completed", 0) + appt_status.get("no_show", 0)
    appts_today = scoped(Appointment).filter(
        Appointment.scheduled_date >= today, Appointment.scheduled_date < today + timedelta(days=1),
        Appointment.status.notin_([AppointmentStatus.CANCELLED])).count()

    # Clinical throughput in the period
    consult_rows = db.query(Consultation.consultation_date, Consultation.diagnosis).filter(
        Consultation.hospital_id == hospital_id, Consultation.consultation_date >= since).all()
    lab_rows = db.query(LabRequest.request_id, LabRequest.status, LabRequest.test_type, LabRequest.requested_date).filter(
        LabRequest.hospital_id == hospital_id, LabRequest.requested_date >= since).all()
    turnaround = db.query(LabRequest.requested_date, LabResult.completed_date).join(
        LabResult, LabResult.request_id == LabRequest.request_id).filter(
        LabRequest.hospital_id == hospital_id, LabResult.completed_date >= since).all()
    hours = [(done - asked).total_seconds() / 3600 for asked, done in turnaround if asked and done and done >= asked]
    rx_rows = db.query(Prescription.status, Prescription.medication_name, Prescription.prescribed_date).filter(
        Prescription.hospital_id == hospital_id, Prescription.prescribed_date >= since).all()
    triage_priority = Counter(
        (p or "unknown").lower() for (p,) in db.query(Triage.priority).filter(
            Triage.hospital_id == hospital_id, Triage.created_at >= since))

    # Right now
    lab_open = scoped(LabRequest).filter(LabRequest.status.in_(["requested", "pending", "in_progress"])).count()
    rx_pending = scoped(Prescription).filter(Prescription.status.in_(["issued", "draft"])).count()
    active_assignments = scoped(Assignment).filter(Assignment.status == AssignmentStatus.ACTIVE).count()
    low_stock = scoped(Drug).filter(Drug.quantity_in_stock <= Drug.reorder_level).order_by(Drug.quantity_in_stock).all()
    feedback_open = db.query(Feedback.category, func.count(Feedback.id)).filter(
        Feedback.hospital_id == hospital_id, Feedback.status.in_(["open", "in_review"])).group_by(Feedback.category).all()

    departments = {d.department_id: d.name for d in scoped(Department)}
    patients_by_dept = Counter(departments.get(d, "Unassigned") for (d,) in db.query(Patient.department_id).filter(
        Patient.hospital_id == hospital_id))

    workload = Counter()
    for (doctor_id,) in db.query(Appointment.doctor_id).filter(
            Appointment.hospital_id == hospital_id, Appointment.scheduled_date >= since,
            Appointment.status.notin_([AppointmentStatus.CANCELLED])):
        workload[doctor_id] += 1
    names = {u.user_id: (u.full_name or u.username) for u in staff}

    return {
        "period": {"days": days, "from": start_day.isoformat(), "to": now.date().isoformat()},
        "kpis": {
            "patients_total": patients_total,
            "patients_new": len(patient_dates),
            "staff_active": len(staff),
            "departments": len(departments),
            "appointments": len(appts),
            "appointments_today": appts_today,
            "appointment_completion_rate": round(appt_status.get("completed", 0) / finished * 100, 1) if finished else None,
            "no_show_rate": round(appt_status.get("no_show", 0) / finished * 100, 1) if finished else None,
            "consultations": len(consult_rows),
            "lab_requests": len(lab_rows),
            "lab_open": lab_open,
            "lab_avg_turnaround_hours": round(sum(hours) / len(hours), 1) if hours else None,
            "prescriptions": len(rx_rows),
            "prescriptions_pending": rx_pending,
            "assignments_active": active_assignments,
            "low_stock_drugs": len(low_stock),
            "open_complaints": dict(feedback_open).get("complaint", 0),
            "open_suggestions": dict(feedback_open).get("suggestion", 0),
        },
        "daily": {
            "patients": _daily(patient_dates, start_day, days),
            "appointments": _daily((d for _, d in appts), start_day, days),
            "consultations": _daily((d for d, _ in consult_rows), start_day, days),
            "lab_requests": _daily((r[3] for r in lab_rows), start_day, days),
        },
        "breakdown": {
            "staff_by_role": [{"label": r, "count": c} for r, c in staff_by_role.most_common()],
            "appointments_by_status": [{"label": s, "count": c} for s, c in appt_status.most_common()],
            "lab_by_status": [{"label": s, "count": c} for s, c in Counter(_value(r[1]) for r in lab_rows).most_common()],
            "prescriptions_by_status": [{"label": s, "count": c} for s, c in Counter(_value(r[0]) for r in rx_rows).most_common()],
            "triage_priority": [{"label": p, "count": c} for p, c in triage_priority.most_common()],
            "patients_by_department": [{"label": d, "count": c} for d, c in patients_by_dept.most_common(10)],
            "top_diagnoses": _top(d for _, d in consult_rows),
            "top_lab_tests": _top(r[2] for r in lab_rows),
            "top_medications": _top(r[1] for r in rx_rows),
            "doctor_workload": [{"label": names.get(d, d or "Unassigned"), "count": c} for d, c in workload.most_common(8)],
        },
        "low_stock": [
            {"drug_id": d.drug_id, "name": d.name, "strength": d.strength,
             "quantity_in_stock": d.quantity_in_stock, "reorder_level": d.reorder_level}
            for d in low_stock[:15]
        ],
    }


@router.get("/export/datasets")
def export_datasets(current_user: dict = Depends(require_permission("admin.data.export"))):
    return {"datasets": [{"key": k, "title": d.title, "description": d.description}
                         for k, d in export_service.DATASETS.items()]}


@router.get("/export")
def export_data(
    format: str = Query("xlsx", pattern="^(xlsx|csv)$"),
    datasets: str = Query("all", description="'all' or comma-separated keys from /admin/export/datasets"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.data.export")),
    hospital_id: str = Depends(get_hospital_id),
):
    """Download the hospital's data: one Excel workbook, one CSV, or a ZIP of CSVs."""
    keys = list(export_service.DATASETS) if datasets == "all" else [k.strip() for k in datasets.split(",") if k.strip()]
    unknown = [k for k in keys if k not in export_service.DATASETS]
    if unknown or not keys:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown dataset(s): {', '.join(unknown) or '-'}")

    stamp = datetime.utcnow().strftime("%Y%m%d-%H%M")
    if format == "xlsx":
        hospital = db.query(Hospital).filter(Hospital.hospital_id == hospital_id).first()
        content = export_service.build_xlsx(db, hospital_id, hospital.name if hospital else "Hospital", keys)
        media, filename = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"welbody-export-{stamp}.xlsx"
    elif len(keys) == 1:
        content = export_service.build_csv(db, hospital_id, keys[0])
        media, filename = "text/csv; charset=utf-8", f"welbody-{keys[0]}-{stamp}.csv"
    else:
        content = export_service.build_csv_zip(db, hospital_id, keys)
        media, filename = "application/zip", f"welbody-export-{stamp}.zip"

    AuditService.log_for_user(db, current_user, "DATA_EXPORT", "/admin/export", "GET",
                              f"format={format} datasets={','.join(keys)}")
    monitor_service.data_export(hospital_id, current_user["user_id"], current_user["username"], ",".join(keys))
    return Response(content=content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
