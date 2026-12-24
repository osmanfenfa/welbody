from sqlalchemy import Column, String, Integer, DateTime, Boolean, ForeignKey, Text, false
from sqlalchemy.orm import relationship
from datetime import datetime
from app.core.crypto import EncryptedText
from app.db.base import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(50), unique=True, index=True, nullable=False)
    username = Column(String(100), nullable=False, unique=True)
    hashed_password = Column(String(255), nullable=True)
    email = Column(String(200), nullable=True)
    full_name = Column(String(200), nullable=True)
    role = Column(String(100), nullable=True)
    hospital_id = Column(String(50), ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=True, index=True)
    department_id = Column(String(50), ForeignKey("departments.department_id", ondelete="SET NULL"), nullable=True, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    # Contact details printed on the staff ID card.
    phone = Column(String(50), nullable=True)
    address = Column(Text, nullable=True)
    # Set when a photo is stored in staff_photos; also lets clients cache-bust the image.
    photo_updated_at = Column(DateTime, nullable=True)
    # Two-step sign-in (TOTP authenticator app). The secret is encrypted at rest; recovery
    # codes are stored as SHA-256 hashes (JSON list); mfa_last_step stops a code being reused.
    mfa_secret = Column(EncryptedText, nullable=True)
    mfa_enabled_at = Column(DateTime, nullable=True)
    mfa_recovery_codes = Column(Text, nullable=True)
    mfa_last_step = Column(Integer, nullable=True)
    # Receives "patient waiting over 2 hours" alerts (set on the Workload page).
    is_triage_lead = Column(Boolean, default=False, nullable=False, server_default=false())
    failed_login_attempts = Column(Integer, default=0, nullable=False, server_default="0")
    locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    department = relationship("Department", back_populates="staff", foreign_keys=[department_id])

    def __repr__(self):
        return f"<User {self.user_id} {self.username}>"
