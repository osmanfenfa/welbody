from app.models.hospital import Hospital           # must be first — all tenanted models FK into it
from app.models.department import Department
from app.models.user import User
from app.models.patient import Patient
from app.models.assignment import Assignment
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.break_glass import BreakGlassAccess
from app.models.care_activity import CareActivity
from app.models.clinical_record import ClinicalRecord, PatientDocument
from app.models.consultation import Consultation
from app.models.drug import Drug
from app.models.feedback import Feedback
from app.models.idempotency import IdempotencyRecord
from app.models.lab import LabRequest, LabResult
from app.models.lab_test_type import LabTestType
from app.models.operations import (
    Announcement, AnnouncementRead, Bed, Equipment, EquipmentEvent, FreeCareEnrolment, HandoverNote,
    LeaveRequest, Notification, Shift, ShiftSwap, StaffCredential, Task, Ward,
)
from app.models.prescription import Prescription
from app.models.refresh_token import RefreshToken
from app.models.security_alert import SecurityAlert
from app.models.staff_badge import StaffBadge
from app.models.staff_photo import StaffPhoto
from app.models.push import PushSubscription
from app.models.sms import SmsMessage
from app.models.supply import Supply
from app.models.training import (TrainingAssessment, TrainingAttempt, TrainingCertificate, TrainingCourse,  # noqa: F401
                                  TrainingEnrolment, TrainingMaterial, TrainingModule, TrainingOpen, TrainingProgress,
                                  TrainingQuestion)
from app.models.triage import Triage
from app.models.trusted_device import TrustedDevice

__all__ = [
    "Announcement", "AnnouncementRead", "Bed", "Equipment", "EquipmentEvent", "FreeCareEnrolment",
    "HandoverNote", "LeaveRequest", "Notification", "Shift", "ShiftSwap", "StaffCredential", "Task", "Ward",
    "Appointment",
    "Assignment",
    "AuditLog",
    "BreakGlassAccess",
    "CareActivity",
    "ClinicalRecord",
    "PatientDocument",
    "Consultation",
    "Department",
    "Drug",
    "Feedback",
    "IdempotencyRecord",
    "Hospital",
    "LabRequest",
    "LabResult",
    "LabTestType",
    "Patient",
    "Prescription",
    "RefreshToken",
    "SecurityAlert",
    "StaffBadge",
    "StaffPhoto",
    "PushSubscription",
    "SmsMessage",
    "Supply",
    "TrainingCourse", "TrainingEnrolment", "TrainingMaterial", "TrainingProgress", "TrainingModule", "TrainingOpen",
    "TrainingAssessment", "TrainingQuestion", "TrainingAttempt", "TrainingCertificate",
    "Triage",
    "TrustedDevice",
    "User",
]
