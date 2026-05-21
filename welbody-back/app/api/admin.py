from uuid import uuid4
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.dependencies import get_db, get_hospital_id, require_admin
from app.core.security import ROLE_PERMISSIONS, STAFF_ROLES, SYSTEM_ROLES, normalize_role
from app.models.hospital import Hospital
from app.models.user import User
from app.schemas.admin import (
    AdminLoginRequest,
    AdminSignupRequest,
    AdminUserCreateRequest,
    AdminUserListResponse,
    AdminUserResponse,
    AdminUserUpdateRequest,
    AuditLogListResponse,
    AuthResponse,
    RoleAssignmentRequest,
    RolePermissionsResponse,
)
from app.core.config import settings
from app.services.audit_service import AuditService
from app.utils.auth_utils import create_refresh_token, encode_token, hash_password, verify_password

router = APIRouter(prefix="/admin", tags=["admin"])


def _resolve_username(db: Session, user_id: Optional[str]) -> Optional[str]:
    if not user_id:
        return None
    db_user = db.query(User).filter(User.user_id == user_id).first()
    return db_user.username if db_user else None


def _permissions_for_role(role: Optional[str]) -> list[str]:
    return ROLE_PERMISSIONS.get(normalize_role(role), [])


def _validate_staff_role(role: str) -> str:
    normalized = normalize_role(role)
    if normalized not in STAFF_ROLES:
        allowed = ", ".join(sorted(STAFF_ROLES))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid staff role. Allowed roles: {allowed}",
        )
    return normalized


def _token_response(user: User, hospital_id: str) -> dict:
    token = encode_token(user.user_id, user.role or "ADMIN", username=user.username, hospital_id=hospital_id)
    return {
        "access_token": token,
        "refresh_token": create_refresh_token(user.user_id),
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user_id": user.user_id,
        "username": user.username,
        "role": user.role,
        "hospital_id": hospital_id,
        "permissions": _permissions_for_role(user.role),
    }


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def admin_signup(payload: AdminSignupRequest, db: Session = Depends(get_db)):
    """
    Register a new hospital + admin account.
    Each hospital gets its own isolated data space.
    """
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already taken")

    hospital_id = f"HOSP-{uuid4().hex[:8].upper()}"
    hospital = Hospital(
        hospital_id=hospital_id,
        name=payload.hospital_name,
        email=payload.email,
        is_active=True,
    )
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
        db=db, event_type="ADMIN_SIGNUP",
        user_id=new_admin.user_id, username=new_admin.username,
        endpoint="/admin/signup", method="POST",
        details=f"Admin signup for hospital {hospital_id} ({payload.hospital_name})",
    )
    return _token_response(new_admin, hospital_id)


@router.post("/login", response_model=AuthResponse)
def admin_login(payload: AdminLoginRequest, db: Session = Depends(get_db)):
    admin = db.query(User).filter(User.username == payload.username).first()
    if not admin or normalize_role(admin.role) != "ADMIN" or not admin.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not verify_password(payload.password, admin.hashed_password or ""):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    hospital_id = admin.hospital_id or ""
    AuditService.log_event(
        db=db, event_type="ADMIN_LOGIN",
        user_id=admin.user_id, username=admin.username,
        endpoint="/admin/login", method="POST",
        details=f"Admin login for hospital {hospital_id}",
    )
    return _token_response(admin, hospital_id)


@router.get("/roles/permissions", response_model=RolePermissionsResponse)
def get_role_permissions(current_user: dict = Depends(require_admin)):
    return {"roles": ROLE_PERMISSIONS}


@router.get("/users", response_model=AdminUserListResponse)
def list_users(
    skip: int = 0,
    limit: int = 100,
    role: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_admin),
    hospital_id: str = Depends(get_hospital_id),
):
    query = db.query(User).filter(User.hospital_id == hospital_id)
    if role:
        normalized_role = normalize_role(role)
        if normalized_role not in SYSTEM_ROLES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role filter")
        query = query.filter(User.role == normalized_role)
    total = query.count()
    users = query.order_by(User.created_at.desc()).offset(skip).limit(limit).all()
    return {"users": users, "total": total}


@router.post("/users", response_model=AdminUserResponse, status_code=status.HTTP_201_CREATED)
def create_staff_user(
    payload: AdminUserCreateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_admin),
    hospital_id: str = Depends(get_hospital_id),
):
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already taken")

    role = _validate_staff_role(payload.role)
    new_user = User(
        user_id=f"USR-{uuid4().hex[:8].upper()}",
        username=payload.username,
        hashed_password=hash_password(payload.password),
        role=role,
        email=payload.email,
        full_name=payload.full_name,
        hospital_id=hospital_id,
        is_active=payload.is_active,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    admin_username = _resolve_username(db, current_user.get("user_id"))
    AuditService.log_event(
        db=db, event_type="USER_CREATED",
        user_id=current_user.get("user_id"), username=admin_username,
        endpoint="/admin/users", method="POST",
        details=f"Created user {new_user.user_id} role={role} hospital={hospital_id}",
    )
    return new_user


@router.get("/users/{user_id}", response_model=AdminUserResponse)
def get_user(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_admin),
    hospital_id: str = Depends(get_hospital_id),
):
    user = db.query(User).filter(User.user_id == user_id, User.hospital_id == hospital_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.put("/users/{user_id}", response_model=AdminUserResponse)
def update_user(
    user_id: str,
    payload: AdminUserUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_admin),
    hospital_id: str = Depends(get_hospital_id),
):
    user = db.query(User).filter(User.user_id == user_id, User.hospital_id == hospital_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if payload.role is not None:
        user.role = _validate_staff_role(payload.role)
    if payload.email is not None:
        user.email = payload.email
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.password is not None:
        user.hashed_password = hash_password(payload.password)

    db.commit()
    db.refresh(user)

    AuditService.log_event(
        db=db, event_type="USER_UPDATED",
        user_id=current_user.get("user_id"), username=_resolve_username(db, current_user.get("user_id")),
        endpoint=f"/admin/users/{user_id}", method="PUT",
        details=f"Updated user {user.user_id}",
    )
    return user


@router.put("/users/{user_id}/role", response_model=AdminUserResponse)
def assign_role(
    user_id: str,
    payload: RoleAssignmentRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_admin),
    hospital_id: str = Depends(get_hospital_id),
):
    user = db.query(User).filter(User.user_id == user_id, User.hospital_id == hospital_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    new_role = _validate_staff_role(payload.role)
    user.role = new_role
    db.commit()
    db.refresh(user)

    AuditService.log_event(
        db=db, event_type="USER_ROLE_UPDATED",
        user_id=current_user.get("user_id"), username=_resolve_username(db, current_user.get("user_id")),
        endpoint=f"/admin/users/{user_id}/role", method="PUT",
        details=f"Assigned role {new_role} to {user.user_id}",
    )
    return user


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_admin),
    hospital_id: str = Depends(get_hospital_id),
):
    if current_user.get("user_id") == user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot delete your own account")

    user = db.query(User).filter(User.user_id == user_id, User.hospital_id == hospital_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    db.delete(user)
    db.commit()

    AuditService.log_event(
        db=db, event_type="USER_DELETED",
        user_id=current_user.get("user_id"), username=_resolve_username(db, current_user.get("user_id")),
        endpoint=f"/admin/users/{user_id}", method="DELETE",
        details=f"Deleted user {user_id} from hospital {hospital_id}",
    )
    return None


@router.get("/audit-logs", response_model=AuditLogListResponse)
def list_audit_logs(
    skip: int = 0,
    limit: int = 100,
    event_type: Optional[str] = None,
    user_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_admin),
):
    total, logs = AuditService.list_logs(
        db=db, skip=skip, limit=limit, event_type=event_type, user_id=user_id,
    )
    return {"logs": logs, "total": total}
