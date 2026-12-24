from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from datetime import datetime
from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.models.lab import LabRequest, LabResult
from app.schemas.lab import LabQueueItem, LabRequestResponse, LabResultCreateRequest, LabResultResponse
from app.services.lab_service import LabService
from app.services import notification_service

router = APIRouter(
    prefix="/lab-technician",
    tags=["lab-tech"],
    # Every lab endpoint needs queue access; writes need their own permission too.
    dependencies=[Depends(require_permission("lab.queue.read"))],
)


def _hospital(hospital_id: str = Depends(get_hospital_id)) -> str:
    return hospital_id


def _queue(requests) -> list[dict]:
    return [LabQueueItem.model_validate(r).model_dump(mode="json") for r in requests]


@router.get("/requests/pending")
def get_pending_requests(skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db), hid: str = Depends(_hospital)):
    total, requests = LabService.get_all_pending_requests(db, hid, skip, limit)
    return {"total_pending": total, "requests": _queue(requests)}


@router.get("/requests/in-progress")
def get_in_progress_requests(skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db), hid: str = Depends(_hospital)):
    total, requests = LabService.get_in_progress_requests(db, hid, skip, limit)
    return {"total_in_progress": total, "requests": _queue(requests)}


@router.get("/requests/by-type/{test_type}")
def get_requests_by_type(test_type: str, skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db), hid: str = Depends(_hospital)):
    q = db.query(LabRequest).filter(
        LabRequest.hospital_id == hid, LabRequest.test_type == test_type,
        LabRequest.status.in_(["requested", "pending", "in_progress"])
    )
    return {"test_type": test_type, "total_pending": q.count(), "requests": q.offset(skip).limit(limit).all()}


@router.get("/requests/by-priority/{priority}")
def get_requests_by_priority(priority: str, skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db), hid: str = Depends(_hospital)):
    if priority not in ["emergency", "urgent", "routine"]:
        raise HTTPException(status_code=400, detail="Priority must be: emergency, urgent, or routine")
    q = db.query(LabRequest).filter(
        LabRequest.hospital_id == hid, LabRequest.priority == priority,
        LabRequest.status.in_(["requested", "pending", "in_progress"])
    )
    return {"priority": priority, "total": q.count(), "requests": q.offset(skip).limit(limit).all()}


@router.get("/requests/{request_id}", response_model=LabRequestResponse)
def get_request_details(request_id: str, db: Session = Depends(get_db), hid: str = Depends(_hospital)):
    req = db.query(LabRequest).filter(LabRequest.request_id == request_id, LabRequest.hospital_id == hid).first()
    if not req:
        raise HTTPException(status_code=404, detail="Lab request not found")
    return req


@router.put("/requests/{request_id}/start", dependencies=[Depends(require_permission("lab.request.update.status"))])
def start_processing_request(request_id: str, db: Session = Depends(get_db), hid: str = Depends(_hospital)):
    req = db.query(LabRequest).filter(LabRequest.request_id == request_id, LabRequest.hospital_id == hid).first()
    if not req:
        raise HTTPException(status_code=404, detail="Lab request not found")
    req.status = "in_progress"
    db.commit()
    db.refresh(req)
    return {"request_id": req.request_id, "status": req.status, "message": "Marked as in progress"}


@router.post("/results", response_model=LabResultResponse, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_permission("lab.result.create"))])
def submit_lab_result(result_data: LabResultCreateRequest, db: Session = Depends(get_db), hid: str = Depends(_hospital)):
    req = db.query(LabRequest).filter(LabRequest.request_id == result_data.request_id, LabRequest.hospital_id == hid).first()
    if not req:
        raise HTTPException(status_code=404, detail="Lab request not found")
    if req.status == "completed" or req.result is not None:
        raise HTTPException(status_code=409, detail="A result was already submitted for this test")
    if req.status == "cancelled":
        raise HTTPException(status_code=409, detail="This test was cancelled")
    result = LabService.submit_lab_result(db, req.patient_id, result_data, hid)
    # "Lab result ready" goes to the doctor who asked for the test (no result in the message).
    flag = (result_data.abnormal_flag or "").strip().lower()
    title = {"critical": "Critical lab result", "abnormal": "Abnormal lab result"}.get(flag, "Lab result ready")
    notification_service.notify(db, hid, [req.doctor_id], "lab_result", f"{title}: {req.test_type}",
                                req.request_id, f"/patients/{req.patient_id}?tab=lab", dedupe=f"lab:{req.request_id}")
    db.commit()
    db.refresh(result)
    return result


@router.get("/results/{result_id}", response_model=LabResultResponse)
def get_result_details(result_id: str, db: Session = Depends(get_db), hid: str = Depends(_hospital)):
    res = db.query(LabResult).filter(LabResult.result_id == result_id, LabResult.hospital_id == hid).first()
    if not res:
        raise HTTPException(status_code=404, detail="Lab result not found")
    return res


@router.get("/completed")
def get_completed_requests(skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db), hid: str = Depends(_hospital)):
    total, requests = LabService.get_completed_requests(db, hid, skip, limit)
    return {"total_completed": total, "requests": _queue(requests)}


@router.get("/workload-summary")
def get_workload_summary(db: Session = Depends(get_db), hid: str = Depends(_hospital)):
    return {"timestamp": datetime.now(), "workload": LabService.get_workload_summary(db, hid)}


@router.get("/dashboard")
def get_lab_technician_dashboard(db: Session = Depends(get_db), hid: str = Depends(_hospital)):
    pending_count, pending = LabService.get_all_pending_requests(db, hid, limit=10)
    in_prog_count, in_prog = LabService.get_in_progress_requests(db, hid, limit=5)
    summary = LabService.get_workload_summary(db, hid)
    return {
        "pending": pending_count,
        "in_progress": in_prog_count,
        "pending_requests": pending,
        "in_progress_requests": in_prog,
        **summary,
        "timestamp": datetime.now(),
    }


@router.get("/statistics")
def get_lab_statistics(db: Session = Depends(get_db), hid: str = Depends(_hospital)):
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    completed = db.query(func.count(LabResult.id)).filter(LabResult.hospital_id == hid, LabResult.completed_date >= today).scalar()
    pending   = db.query(func.count(LabRequest.id)).filter(LabRequest.hospital_id == hid, LabRequest.status.in_(["requested","pending"])).scalar()
    in_prog   = db.query(func.count(LabRequest.id)).filter(LabRequest.hospital_id == hid, LabRequest.status == "in_progress").scalar()
    return {"completed_today": completed, "pending": pending, "in_progress": in_prog, "total_active": pending + in_prog}
