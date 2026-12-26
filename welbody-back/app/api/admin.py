from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core import password_policy, rate_limit
from app.core.config import settings
from app.core.dependencies import get_db, get_hospital_id, require_permission
from app.core.security import ROLE_PERMISSIONS, STAFF_ROLES, SYSTEM_ROLES, normalize_role
from app.models.hospital import Hospital
from app.models.staff_photo import StaffPhoto
from app.models.user import User
from app.schemas.admin import (
    AdminLoginRequest,
    AdminSignupRequest,
    AdminSignupVerified,
    AdminUserCreateRequest,
    AdminUserListResponse,
    AdminUserResponse,
    AdminUserUpdateRequest,
    AuditLogListResponse,
    AuthResponse,
    RoleAssignmentRequest,
    RolePermissionsResponse,
)
from app.db.tenant import system_access
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService, utcnow
from app.services import hospital_status, login_flow, photo_service, signup_email, staff_import_service
from app.utils.auth_utils import hash_password

router = APIRouter(prefix="/admin", tags=["admin"])


def _validate_staff_role(role: str) -> str:
    normalized = normalize_role(role)
    if normalized not in STAFF_ROLES:
        allowed = ", ".join(sorted(STAFF_ROLES))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid staff role. Allowed roles: {allowed}",
        )
    return normalized


def _user_in_hospital_or_404(db: Session, user_id: str, hospital_id: str) -> User:
    user = db.query(User).filter(User.user_id == user_id, User.hospital_id == hospital_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


def _check_signup(db: Session, payload: AdminSignupRequest) -> None:
    password_policy.check(payload.password, [payload.username, payload.hospital_name, payload.email])
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already taken")


@router.post("/signup/email-code", dependencies=[Depends(rate_limit.signup_code)])
def signup_email_code(payload: AdminSignupRequest, db: Session = Depends(get_db)):
    """First step of a sign-up: checks the form, then emails a code to the address. Creates nothing."""
    if not settings.EMAIL_VERIFICATION_REQUIRED:
        return {"required": False}
    if not payload.email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Enter your email address.")
    with system_access(db):
        _check_signup(db, payload)
        db.rollback()  # give the connection back: sending can take some seconds
    return {"required": True, "email_token": signup_email.send_code(payload.email, payload.full_name), "minutes": signup_email.MINUTES}


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def admin_signup(payload: AdminSignupVerified, request: Request, response: Response, db: Session = Depends(get_db)):
    """Register a new hospital and its first admin account. Each hospital's data is isolated.
    With EMAIL_VERIFICATION_REQUIRED nothing is created without the code sent to the address.
    With HOSPITAL_APPROVAL_REQUIRED the hospital waits for the Super Admin: the answer is 202 and
    nobody can sign in yet. Otherwise it starts at once (428 mfa_setup_required for the admin)."""
    verified = settings.EMAIL_VERIFICATION_REQUIRED
    code_id = signup_email.check(payload.email, payload.email_token, payload.email_code) if verified else None
    rate_limit.signup(request)  # after the code: a mistyped code is not a sign-up
    # Creates a new tenant: the global username check and the inserts run before any hospital context exists.
    with system_access(db):
        _check_signup(db, payload)
        if code_id:
            signup_email.use(code_id)

        hospital_id = f"HOSP-{uuid4().hex[:8].upper()}"
        waiting = settings.HOSPITAL_APPROVAL_REQUIRED
        hospital = Hospital(hospital_id=hospital_id, name=payload.hospital_name, email=payload.email, is_active=not waiting,
                            status=hospital_status.PENDING if waiting else hospital_status.ACTIVE)
        new_admin = User(
            user_id=f"USR-{uuid4().hex[:8].upper()}",
            username=payload.username,
            hashed_password=hash_password(payload.password),
            email=payload.email,
            full_name=payload.full_name,
            role="ADMIN",
            hospital_id=hospital_id,
            is_active=True,
        )
        db.add(hospital)
        db.add(new_admin)
        db.commit()
        db.refresh(new_admin)

        AuditService.log_event(
            db=db, event_type="ADMIN_SIGNUP", hospital_id=hospital_id,
            user_id=new_admin.user_id, username=new_admin.username,
            endpoint="/admin/signup", method="POST",
            ip_address=request.client.host if request.client else None,
            details=f"Hospital {hospital_id} ({payload.hospital_name}) registered" + ("; email address verified" if verified else ""),
        )
        if waiting:
            return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content={
                "status": hospital_status.PENDING, "message": hospital_status.message(hospital_status.PENDING)})
        return login_flow.finish(db, request, response, new_admin, "LOGIN", "/admin/signup")


@router.post("/login", response_model=AuthResponse, dependencies=[Depends(rate_limit.sign_in)])
def admin_login(payload: AdminLoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    with system_access(db):
        admin = login_flow.check_password(db, request, payload.username, payload.password, required_role="ADMIN")
        return login_flow.finish(db, request, response, admin, "ADMIN_LOGIN", "/admin/login")


@router.get("/roles/permissions", response_model=RolePermissionsResponse)
def get_role_permissions(current_user: dict = Depends(require_permission("admin.role.manage"))):
    return {"roles": {r: p for r, p in ROLE_PERMISSIONS.items() if r in SYSTEM_ROLES}}


class HospitalDetails(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    address: Optional[str] = Field(default=None, max_length=500)
    phone: Optional[str] = Field(default=None, max_length=50)
    email: Optional[EmailStr] = None


def _hospital_json(h: Hospital) -> dict:
    return {"hospital_id": h.hospital_id, "name": h.name, "address": h.address, "phone": h.phone, "email": h.email}


@router.get("/hospital")
def get_hospital_details(db: Session = Depends(get_db),
                         current_user: dict = Depends(require_permission("hospital.manage")),
                         hospital_id: str = Depends(get_hospital_id)):
    """The hospital's name and contact details, printed on reports, ID cards and certificates."""
    h = db.query(Hospital).filter(Hospital.hospital_id == hospital_id).first()
    if not h:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")
    return _hospital_json(h)


@router.put("/hospital")
def update_hospital_details(payload: HospitalDetails, db: Session = Depends(get_db),
                            current_user: dict = Depends(require_permission("hospital.manage")),
                            hospital_id: str = Depends(get_hospital_id)):
    h = db.query(Hospital).filter(Hospital.hospital_id == hospital_id).first()
    if not h:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")
    h.name = payload.name.strip()
    h.address = (payload.address or "").strip() or None
    h.phone = (payload.phone or "").strip() or None
    h.email = payload.email or None
    db.commit()
    AuditService.log_for_user(db, current_user, "HOSPITAL_UPDATED", "/admin/hospital", "PUT", "Updated hospital details")
    return _hospital_json(h)


@router.get("/users", response_model=AdminUserListResponse)
def list_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    role: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.user.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    query = db.query(User).filter(User.hospital_id == hospital_id)
    if role:
        normalized_role = normalize_role(role)
        if normalized_role not in SYSTEM_ROLES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role filter")
        query = query.filter(User.role == normalized_role)
    total = query.count()
    users = query.order_by(User.created_at.desc(), User.id.desc()).offset(skip).limit(min(limit, 500)).all()
    return {"users": users, "total": total}


@router.post("/users", response_model=AdminUserResponse, status_code=status.HTTP_201_CREATED)
def create_staff_user(
    payload: AdminUserCreateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.user.create")),
    hospital_id: str = Depends(get_hospital_id),
):
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already taken")

    role = _validate_staff_role(payload.role)
    password_policy.check(payload.password, [payload.username, payload.full_name])
    new_user = User(
        user_id=f"USR-{uuid4().hex[:8].upper()}",
        username=payload.username,
        hashed_password=hash_password(payload.password),
        role=role,
        email=payload.email,
        full_name=payload.full_name,
        phone=payload.phone or None,
        address=payload.address or None,
        hospital_id=hospital_id,
        is_active=payload.is_active,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    AuditService.log_for_user(db, current_user, "USER_CREATED", "/admin/users", "POST",
                              f"Created user {new_user.user_id} role={role}")
    return new_user


@router.get("/staff-import/template")
def staff_import_template(
    format: str = Query("xlsx", pattern="^(xlsx|csv)$"),
    current_user: dict = Depends(require_permission("admin.user.create")),
):
    data = staff_import_service.template(format)
    media = "text/csv; charset=utf-8" if format == "csv" else \
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(content=data, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="staff-template.{format}"'})


@router.post("/staff-import")
async def staff_import(
    request: Request,
    dry_run: bool = True,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.user.create")),
    hospital_id: str = Depends(get_hospital_id),
):
    """Add many staff from an .xlsx or .csv file sent as the raw request body.

    dry_run=true (default) only checks the file. dry_run=false creates the accounts that
    passed and returns each one's temporary password, once (never stored in readable form).
    """
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > staff_import_service.MAX_BYTES:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="The file is larger than 2 MB.")
    analysis = await run_in_threadpool(staff_import_service.analyse, db, hospital_id, bytes(body))
    result = staff_import_service.public(analysis)
    if not dry_run:
        if not analysis["summary"]["create"]:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No valid rows to import.")
        result["created"] = await run_in_threadpool(staff_import_service.apply, db, hospital_id, analysis)
        AuditService.log_for_user(db, current_user, "STAFF_IMPORT", "/admin/staff-import", "POST",
                                  f"Bulk upload: {len(result['created'])} accounts created")
    response = JSONResponse(content=jsonable_encoder(result))
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/users/{user_id}", response_model=AdminUserResponse)
def get_user(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.user.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    return _user_in_hospital_or_404(db, user_id, hospital_id)


@router.put("/users/{user_id}", response_model=AdminUserResponse)
def update_user(
    user_id: str,
    payload: AdminUserUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.user.update")),
    hospital_id: str = Depends(get_hospital_id),
):
    user = _user_in_hospital_or_404(db, user_id, hospital_id)
    if user.user_id == current_user["user_id"] and (payload.role is not None or payload.is_active is False):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot change your own role or deactivate yourself")

    end_sessions = False
    if payload.role is not None:
        new_role = _validate_staff_role(payload.role)
        end_sessions |= new_role != normalize_role(user.role)
        user.role = new_role
    # Contact fields: whatever the form sent is saved, so a blank value clears it.
    for field in ("email", "phone", "address"):
        if field in payload.model_fields_set:
            setattr(user, field, getattr(payload, field) or None)
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.is_active is not None:
        end_sessions |= user.is_active and not payload.is_active
        user.is_active = payload.is_active
    if payload.password is not None:
        password_policy.check(payload.password, [user.username, user.full_name])
        user.hashed_password = hash_password(payload.password)
        user.failed_login_attempts = 0
        user.locked_until = None
        end_sessions = True

    if end_sessions:
        AuthService.revoke_all_for_user(db, user.user_id)
    db.commit()
    db.refresh(user)

    AuditService.log_for_user(db, current_user, "USER_UPDATED", f"/admin/users/{user_id}", "PUT",
                              f"Updated user {user.user_id}" + (" (sessions revoked)" if end_sessions else ""))
    return user


@router.put("/users/{user_id}/role", response_model=AdminUserResponse)
def assign_role(
    user_id: str,
    payload: RoleAssignmentRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.role.manage")),
    hospital_id: str = Depends(get_hospital_id),
):
    user = _user_in_hospital_or_404(db, user_id, hospital_id)
    if user.user_id == current_user["user_id"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot change your own role")

    new_role = _validate_staff_role(payload.role)
    user.role = new_role
    AuthService.revoke_all_for_user(db, user.user_id)
    db.commit()
    db.refresh(user)

    AuditService.log_for_user(db, current_user, "USER_ROLE_UPDATED", f"/admin/users/{user_id}/role", "PUT",
                              f"Assigned role {new_role} to {user.user_id}")
    return user


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.user.delete")),
    hospital_id: str = Depends(get_hospital_id),
):
    if current_user.get("user_id") == user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot delete your own account")

    user = _user_in_hospital_or_404(db, user_id, hospital_id)
    AuthService.revoke_all_for_user(db, user.user_id)
    db.delete(user)
    db.commit()

    AuditService.log_for_user(db, current_user, "USER_DELETED", f"/admin/users/{user_id}", "DELETE",
                              f"Deleted user {user_id}")
    return None


# ── Staff photo (printed on the ID card) ───────────────────────────────────
# The image is sent as the raw request body (Content-Type: image/jpeg, image/png or
# image/webp) and stored re-encoded; see app/services/photo_service.py.
@router.put("/users/{user_id}/photo", response_model=AdminUserResponse)
async def upload_staff_photo(
    user_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.user.update")),
    hospital_id: str = Depends(get_hospital_id),
):
    user = _user_in_hospital_or_404(db, user_id, hospital_id)
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > photo_service.MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="The photo is larger than 8 MB.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > photo_service.MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="The photo is larger than 8 MB.")
    jpeg = await run_in_threadpool(photo_service.normalise, bytes(body))

    now = utcnow()
    photo = db.query(StaffPhoto).filter(StaffPhoto.user_id == user.user_id).first()
    if photo is None:
        photo = StaffPhoto(user_id=user.user_id, hospital_id=hospital_id)
        db.add(photo)
    photo.content = jpeg
    photo.mime_type = "image/jpeg"
    photo.updated_at = now
    user.photo_updated_at = now
    db.commit()
    db.refresh(user)
    AuditService.log_for_user(db, current_user, "STAFF_PHOTO_UPDATED", f"/admin/users/{user_id}/photo", "PUT",
                              f"Photo set for {user.user_id}")
    return user


@router.get("/users/{user_id}/photo")
def get_staff_photo(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.user.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    _user_in_hospital_or_404(db, user_id, hospital_id)
    photo = db.query(StaffPhoto).filter(StaffPhoto.user_id == user_id, StaffPhoto.hospital_id == hospital_id).first()
    if not photo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No photo")
    return Response(content=photo.content, media_type=photo.mime_type,
                    headers={"Cache-Control": "private, max-age=300"})


@router.delete("/users/{user_id}/photo", status_code=status.HTTP_204_NO_CONTENT)
def delete_staff_photo(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.user.update")),
    hospital_id: str = Depends(get_hospital_id),
):
    user = _user_in_hospital_or_404(db, user_id, hospital_id)
    db.query(StaffPhoto).filter(StaffPhoto.user_id == user.user_id).delete(synchronize_session=False)
    user.photo_updated_at = None
    db.commit()
    AuditService.log_for_user(db, current_user, "STAFF_PHOTO_REMOVED", f"/admin/users/{user_id}/photo", "DELETE",
                              f"Photo removed for {user.user_id}")
    return None


@router.get("/audit-logs", response_model=AuditLogListResponse)
def list_audit_logs(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    event_type: Optional[str] = None,
    user_id: Optional[str] = None,
    patient_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_permission("admin.audit.read")),
    hospital_id: str = Depends(get_hospital_id),
):
    """Audit trail, newest first. With patient_id: everyone who viewed or changed that record."""
    total, logs = AuditService.list_logs(
        db=db, hospital_id=hospital_id, skip=max(skip, 0), limit=max(1, min(limit, 500)),
        event_type=event_type, user_id=user_id, patient_id=patient_id.strip() if patient_id else None,
    )
    return {"logs": logs, "total": total}
