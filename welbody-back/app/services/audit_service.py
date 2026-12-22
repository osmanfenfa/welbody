from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models.audit import AuditLog

logger = get_logger(__name__)


class AuditService:
    @staticmethod
    def log_event(
        db: Session,
        event_type: str,
        hospital_id: Optional[str] = None,
        user_id: Optional[str] = None,
        username: Optional[str] = None,
        endpoint: Optional[str] = None,
        method: Optional[str] = None,
        details: Optional[str] = None,
        status_code: Optional[int] = None,
        ip_address: Optional[str] = None,
    ) -> Optional[AuditLog]:
        try:
            log = AuditLog(
                event_type=event_type,
                hospital_id=hospital_id,
                user_id=user_id,
                username=username,
                endpoint=endpoint,
                method=method,
                details=details,
                status_code=status_code,
                ip_address=ip_address,
            )
            db.add(log)
            db.commit()
            return log
        except Exception:
            # An audit failure must not break the request, but it must never be silent.
            db.rollback()
            logger.exception("failed to write audit log", extra={"event_type": event_type})
            return None

    @staticmethod
    def log_for_user(db: Session, current_user: dict, event_type: str, endpoint: str, method: str, details: str) -> None:
        AuditService.log_event(
            db=db,
            event_type=event_type,
            hospital_id=current_user.get("hospital_id"),
            user_id=current_user.get("user_id"),
            username=current_user.get("username"),
            endpoint=endpoint,
            method=method,
            details=details,
        )

    @staticmethod
    def list_logs(
        db: Session,
        hospital_id: str,
        skip: int = 0,
        limit: int = 100,
        event_type: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> Tuple[int, List[AuditLog]]:
        query = db.query(AuditLog).filter(AuditLog.hospital_id == hospital_id)
        if event_type:
            query = query.filter(AuditLog.event_type == event_type)
        if user_id:
            query = query.filter(AuditLog.user_id == user_id)
        total = query.count()
        logs = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).offset(skip).limit(limit).all()
        return total, logs
