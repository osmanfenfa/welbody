"""Running the hospital day to day: rota and attendance, leave, announcements, staff
credentials, wards and beds, shift handover, tasks and notifications, free-care
programmes and equipment. Every table is per hospital (row-level security on PostgreSQL,
migration 0008). Dates are ISO strings (YYYY-MM-DD), times HH:MM, moments UTC datetimes.
"""
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, false
from sqlalchemy.sql import func

from app.core.crypto import EncryptedText
from app.db.base import Base

HOSPITAL_FK = "hospitals.hospital_id"
USER_FK = "users.user_id"


def _hospital():
    return Column(String(50), ForeignKey(HOSPITAL_FK, ondelete="CASCADE"), nullable=False, index=True)


class Shift(Base):
    """One person on duty for one shift: the weekly rota is a set of these."""
    __tablename__ = "shifts"

    id = Column(Integer, primary_key=True, index=True)
    shift_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    user_id = Column(String(50), ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False, index=True)
    staff_name = Column(String(200), nullable=False)
    staff_role = Column(String(40), nullable=True)
    shift_date = Column(String(10), nullable=False, index=True)
    shift_type = Column(String(20), nullable=False)          # Morning, Afternoon, Night, Day, Custom
    start_time = Column(String(5), nullable=False)
    end_time = Column(String(5), nullable=False)
    ward = Column(String(100), nullable=True)
    status = Column(String(20), nullable=False, default="Scheduled", server_default="Scheduled")  # Scheduled, On Leave, Cancelled
    clock_in_at = Column(DateTime, nullable=True)
    clock_out_at = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)
    created_by_name = Column(String(200), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class ShiftSwap(Base):
    """A request to give one's shift to a colleague: the colleague agrees, then the admin approves."""
    __tablename__ = "shift_swaps"

    id = Column(Integer, primary_key=True, index=True)
    swap_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    shift_id = Column(String(50), ForeignKey("shifts.shift_id", ondelete="CASCADE"), nullable=False, index=True)
    requester_id = Column(String(50), ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False, index=True)
    requester_name = Column(String(200), nullable=False)
    colleague_id = Column(String(50), ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False, index=True)
    colleague_name = Column(String(200), nullable=False)
    reason = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, index=True)   # Waiting for colleague, Waiting for approval, Approved, Declined, Rejected, Cancelled
    decided_by_name = Column(String(200), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)


class LeaveRequest(Base):
    __tablename__ = "leave_requests"

    id = Column(Integer, primary_key=True, index=True)
    leave_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    user_id = Column(String(50), ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False, index=True)
    staff_name = Column(String(200), nullable=False)
    staff_role = Column(String(40), nullable=True)
    leave_type = Column(String(30), nullable=False)
    start_date = Column(String(10), nullable=False, index=True)
    end_date = Column(String(10), nullable=False, index=True)
    reason = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="Pending", server_default="Pending", index=True)  # Pending, Approved, Rejected, Cancelled
    decided_by_name = Column(String(200), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    decision_note = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)


class Announcement(Base):
    __tablename__ = "announcements"

    id = Column(Integer, primary_key=True, index=True)
    announcement_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    title = Column(String(200), nullable=False)
    body = Column(Text, nullable=False)
    audience = Column(String(300), nullable=False, default="ALL", server_default="ALL")  # ALL or comma-separated roles
    priority = Column(String(20), nullable=False, default="Normal", server_default="Normal")  # Normal, Important, Urgent
    created_by_name = Column(String(200), nullable=True)
    expires_on = Column(String(10), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)


class AnnouncementRead(Base):
    __tablename__ = "announcement_reads"
    __table_args__ = (UniqueConstraint("announcement_id", "user_id", name="uq_announcement_read"),)

    id = Column(Integer, primary_key=True, index=True)
    hospital_id = _hospital()
    announcement_id = Column(String(50), ForeignKey("announcements.announcement_id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(50), ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False, index=True)
    read_at = Column(DateTime, server_default=func.now(), nullable=False)


class StaffCredential(Base):
    """A licence, professional registration, training course or certificate, with its expiry."""
    __tablename__ = "staff_credentials"

    id = Column(Integer, primary_key=True, index=True)
    credential_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    user_id = Column(String(50), ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False, index=True)
    staff_name = Column(String(200), nullable=False)
    kind = Column(String(30), nullable=False)          # Licence, Registration, Training, Certificate
    name = Column(String(200), nullable=False)
    number = Column(String(100), nullable=True)
    issuer = Column(String(200), nullable=True)
    issued_on = Column(String(10), nullable=True)
    expires_on = Column(String(10), nullable=True, index=True)
    notes = Column(Text, nullable=True)
    # Set when the record comes from a training course finished in Welbody (migration 0009).
    course_id = Column(String(50), nullable=True, index=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class Ward(Base):
    __tablename__ = "wards"

    id = Column(Integer, primary_key=True, index=True)
    ward_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    name = Column(String(100), nullable=False)
    kind = Column(String(50), nullable=True)           # Medical, Surgical, Maternity, Paediatric...
    created_at = Column(DateTime, server_default=func.now(), nullable=False)


class Bed(Base):
    __tablename__ = "beds"

    id = Column(Integer, primary_key=True, index=True)
    bed_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    ward_id = Column(String(50), ForeignKey("wards.ward_id", ondelete="CASCADE"), nullable=False, index=True)
    label = Column(String(30), nullable=False)
    status = Column(String(20), nullable=False, default="Free", server_default="Free")  # Free, Occupied, Cleaning, Reserved, Out of service
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="SET NULL"), nullable=True, index=True)
    encounter_id = Column(String(50), nullable=True)
    occupied_since = Column(DateTime, nullable=True)
    expected_discharge = Column(String(10), nullable=True)
    ready_to_go_home = Column(Boolean, nullable=False, default=False, server_default=false())
    ready_marked_by = Column(String(200), nullable=True)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class HandoverNote(Base):
    """Shift handover for one patient, in SBAR form (encrypted at rest)."""
    __tablename__ = "handover_notes"

    id = Column(Integer, primary_key=True, index=True)
    note_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    situation = Column(EncryptedText, nullable=False)
    background = Column(EncryptedText, nullable=True)
    assessment = Column(EncryptedText, nullable=True)
    recommendation = Column(EncryptedText, nullable=True)
    author_id = Column(String(50), ForeignKey(USER_FK, ondelete="SET NULL"), nullable=True)
    author_name = Column(String(200), nullable=True)
    author_role = Column(String(40), nullable=True)
    acknowledged_by_name = Column(String(200), nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False, index=True)


class Task(Base):
    """Something one person must do, by a time: "Reassess bed 4 in 30 minutes"."""
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    title = Column(String(200), nullable=False)
    kind = Column(String(20), nullable=False, default="general", server_default="general")  # general, reassess
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="SET NULL"), nullable=True, index=True)
    assignee_id = Column(String(50), ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False, index=True)
    assignee_name = Column(String(200), nullable=False)
    created_by_id = Column(String(50), ForeignKey(USER_FK, ondelete="SET NULL"), nullable=True)
    created_by_name = Column(String(200), nullable=True)
    due_at = Column(DateTime, nullable=False, index=True)
    status = Column(String(20), nullable=False, default="Open", server_default="Open", index=True)  # Open, Done, Cancelled
    done_at = Column(DateTime, nullable=True)
    done_by_name = Column(String(200), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)


class Notification(Base):
    """One message to one person. dedupe_key stops the same alert being sent twice."""
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key", name="uq_notification_dedupe"),)

    id = Column(Integer, primary_key=True, index=True)
    notification_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    user_id = Column(String(50), ForeignKey(USER_FK, ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(30), nullable=False)
    title = Column(String(200), nullable=False)
    body = Column(Text, nullable=True)
    link = Column(String(300), nullable=True)
    dedupe_key = Column(String(150), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False, index=True)
    read_at = Column(DateTime, nullable=True)


class FreeCareEnrolment(Base):
    """A patient covered by a free-care programme (pregnant women, children under five...)."""
    __tablename__ = "free_care_enrolments"

    id = Column(Integer, primary_key=True, index=True)
    enrolment_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    patient_id = Column(String(50), ForeignKey("patients.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    programme = Column(String(60), nullable=False, index=True)
    evidence = Column(String(100), nullable=False)          # what proved eligibility: ANC card, birth certificate...
    evidence_reference = Column(String(100), nullable=True)
    valid_from = Column(String(10), nullable=False)
    valid_until = Column(String(10), nullable=True)
    status = Column(String(20), nullable=False, default="Active", server_default="Active")  # Active, Ended
    enrolled_by_name = Column(String(200), nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    ended_at = Column(DateTime, nullable=True)


class Equipment(Base):
    __tablename__ = "equipment"

    id = Column(Integer, primary_key=True, index=True)
    equipment_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    name = Column(String(150), nullable=False)
    category = Column(String(60), nullable=True)
    serial_number = Column(String(100), nullable=True)
    location = Column(String(150), nullable=True)
    status = Column(String(30), nullable=False, default="Working", server_default="Working")  # Working, Needs service, Faulty, Out of service
    last_service_date = Column(String(10), nullable=True)
    service_interval_days = Column(Integer, nullable=True)
    next_service_date = Column(String(10), nullable=True, index=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class EquipmentEvent(Base):
    """A fault reported from the ward, a service or a repair."""
    __tablename__ = "equipment_events"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String(50), unique=True, index=True, nullable=False)
    hospital_id = _hospital()
    equipment_id = Column(String(50), ForeignKey("equipment.equipment_id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(20), nullable=False)          # Fault, Service, Repair, Note
    description = Column(Text, nullable=False)
    reported_by_name = Column(String(200), nullable=True)
    reported_by_role = Column(String(40), nullable=True)
    status = Column(String(20), nullable=True)         # faults: Open, Resolved
    resolved_by_name = Column(String(200), nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
