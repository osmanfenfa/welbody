from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator

class AdminSignupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=1, max_length=128)
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    hospital_name: str = Field(min_length=2, max_length=200, description="Name of the hospital / clinic")

    @field_validator("username", "hospital_name", "full_name", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v

class AdminSignupVerified(AdminSignupRequest):
    # From /admin/signup/email-code, and the code in the email.
    email_token: Optional[str] = Field(default=None, max_length=2000)
    email_code: Optional[str] = Field(default=None, max_length=20)

class AdminLoginRequest(BaseModel):
    username: str
    password: str

class AuthResponse(BaseModel):
    """Returned by every login/refresh. The refresh token is set as an httpOnly cookie, never in the body."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str
    username: str
    role: str
    hospital_id: Optional[str] = None
    permissions: List[str]
    hospital_name: Optional[str] = None
    # Features the Super Admin switched off for this hospital: the app hides their pages.
    disabled_features: List[str] = []
    idle_timeout_minutes: int = 30
    mfa_enabled: bool = False
    # Only right after two-step sign-in is turned on: shown once, never again.
    recovery_codes: Optional[List[str]] = None

class _StaffContact(BaseModel):
    """Contact details; phone and address are printed on the staff ID card."""
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(default=None, max_length=50)
    address: Optional[str] = Field(default=None, max_length=300)

    @field_validator("phone", "address", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("email", mode="before")
    @classmethod
    def _blank_email(cls, v):
        # Forms send "" for an empty optional field.
        return None if isinstance(v, str) and not v.strip() else v


class AdminUserCreateRequest(_StaffContact):
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=1, max_length=128)
    role: str
    full_name: Optional[str] = None
    is_active: bool = True

class AdminUserUpdateRequest(_StaffContact):
    role: Optional[str] = None
    full_name: Optional[str] = None
    password: Optional[str] = Field(default=None, min_length=1, max_length=128)
    is_active: Optional[bool] = None

class RoleAssignmentRequest(BaseModel):
    role: str

class AdminUserResponse(BaseModel):
    user_id: str
    username: str
    role: Optional[str]
    email: Optional[str]
    full_name: Optional[str]
    department_id: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    photo_updated_at: Optional[datetime] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class AdminUserListResponse(BaseModel):
    users: List[AdminUserResponse]
    total: int

class RolePermissionsResponse(BaseModel):
    roles: Dict[str, List[str]]

class AuditLogResponse(BaseModel):
    id: int
    event_type: str
    user_id: Optional[str]
    username: Optional[str]
    endpoint: Optional[str]
    method: Optional[str]
    status_code: Optional[int] = None
    ip_address: Optional[str] = None
    patient_id: Optional[str] = None
    details: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True

class AuditLogListResponse(BaseModel):
    logs: List[AuditLogResponse]
    total: int