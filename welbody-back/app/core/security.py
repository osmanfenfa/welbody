"""
Roles and permissions: the single source of truth for authorization.

Every endpoint declares the permission it needs with `require_permission(...)`;
a role can call an endpoint only if its list below contains that permission.
The same lists are sent to the frontend at login so the UI can hide what the
user cannot do, but the server never relies on the UI for enforcement.

ADMIN is a system administrator (staff accounts, departments, inventory,
scheduling, audit, care-team assignments, analytics and data export). It holds no
clinical permissions: writing clinical records, prescribing and dispensing belong
to clinical roles. Analytics are aggregates; the data export is the one place an
admin can read clinical rows, and every export is audit-logged.
"""
from typing import Dict, FrozenSet, Set

SYSTEM_ROLES: Set[str] = {
    "ADMIN",
    "DOCTOR",
    "ATTENDING_DOCTOR",
    "NURSE",
    "SURGEON",
    "TRIAGE",
    "LAB_TECHNICIAN",
    "PHARMACIST",
}

STAFF_ROLES: Set[str] = SYSTEM_ROLES - {"ADMIN"}

# Runs Welbody itself, above the hospitals (app/api/platform.py). Not in SYSTEM_ROLES: it belongs
# to no hospital, no hospital can give it to anyone, and it cannot open patient data.
# Made only with scripts/create_super_admin.py.
SUPER_ADMIN = "SUPER_ADMIN"

# Every account, admin included.
_EVERYONE = [
    "department.read", "appointment.read", "staff.directory.read",
    # Hospital operations (app/api/operations): the rota, announcements, my notifications and
    # tasks, and reporting an equipment fault from the ward.
    "rota.read", "announcement.read", "notification.read", "task.manage", "equipment.read", "equipment.report",
    # Giving a task to a colleague (not only to yourself).
    "task.assign",
]
# Every clinical and support account (not ADMIN): they send complaints/suggestions to the admin,
# clock in and out, ask for shift swaps and leave, and see their own licences and training.
_EVERY_STAFF_MEMBER = [*_EVERYONE, "feedback.create", "rota.clock", "rota.swap.request", "leave.request",
                       "credential.read.own", "training.take"]

ROLE_PERMISSIONS: Dict[str, list[str]] = {
    SUPER_ADMIN: ["platform.hospital.read", "platform.hospital.manage"],
    "ADMIN": [
        "admin.user.create",
        "admin.user.read",
        "admin.user.update",
        "admin.user.delete",
        "admin.role.manage",
        "admin.audit.read",
        "admin.department.manage",
        "admin.analytics.read",
        "admin.data.export",
        "admin.feedback.manage",
        "admin.badge.manage",
        "admin.security.manage",
        "fhir.export",
        "record.admin.read",
        "record.admin.edit",
        "appointment.manage",
        "patient.lookup",
        "assignment.create",
        "assignment.read",
        "lab.catalog.read",
        "lab.catalog.manage",
        "inventory.drug.read",
        "inventory.drug.manage",
        "inventory.drug.update_stock",
        "inventory.supply.read",
        "inventory.supply.manage",
        # operations
        "rota.manage",
        "leave.manage",
        "announcement.manage",
        "credential.manage",
        "training.manage",
        "hospital.manage",
        "workload.read",
        "ward.read",
        "ward.manage",
        "bed.assign",
        "freecare.enrol",
        "freecare.read",
        "freecare.claims",
        "equipment.manage",
        *_EVERYONE,
    ],
    "DOCTOR": [
        "patient.read",
        "record.read",
        "record.care.edit",
        "record.document.manage",
        "fhir.export",
        "patient.lookup",
        "report.generate",
        "formulary.read",
        "lab.catalog.read",
        "consultation.create",
        "consultation.read",
        "lab.request.create",
        "lab.request.read",
        "lab.result.read",
        "assignment.create",
        "assignment.read",
        "prescription.create",
        "prescription.read",
        "appointment.manage",
        # operations
        "workload.read",
        "ward.read",
        "bed.assign",
        "bed.discharge",
        "handover.read",
        "handover.write",
        "freecare.read",
        *_EVERY_STAFF_MEMBER,
    ],
    # Works as a doctor (sees, consults, orders tests, prescribes, admits), but does not
    # hand out work: no nurse/surgeon care assignments, no tasks for colleagues, no
    # staff workload view.
    "ATTENDING_DOCTOR": [
        p for p in [
            "patient.read",
            "record.read",
            "record.care.edit",
            "record.document.manage",
            "fhir.export",
            "patient.lookup",
            "report.generate",
            "formulary.read",
            "lab.catalog.read",
            "consultation.create",
            "consultation.read",
            "lab.request.create",
            "lab.request.read",
            "lab.result.read",
            "assignment.read",
            "prescription.create",
            "prescription.read",
            "appointment.manage",
            # operations
            "ward.read",
            "bed.assign",
            "bed.discharge",
            "handover.read",
            "handover.write",
            "freecare.read",
            *_EVERY_STAFF_MEMBER,
        ] if p != "task.assign"
    ],
    "NURSE": [
        "assignment.read.own",
        "patient.read.assigned",
        "care_activity.create",
        "care_activity.read",
        # operations
        "ward.read",
        "bed.assign",
        "handover.read",
        "handover.write",
        *_EVERY_STAFF_MEMBER,
    ],
    "SURGEON": [
        "assignment.read.own",
        "patient.read.assigned",
        "care_activity.read",
        # operations
        "ward.read",
        "bed.discharge",
        "handover.read",
        "handover.write",
        *_EVERY_STAFF_MEMBER,
    ],
    "TRIAGE": [
        "patient.create",
        "record.read",
        "record.intake.edit",
        "record.document.manage",
        "patient.read",
        "patient.update",
        "patient.lookup",
        "patient.card.print",
        "appointment.manage",
        # operations
        "ward.read",
        "bed.assign",
        "handover.read",
        "handover.write",
        "freecare.enrol",
        "freecare.read",
        *_EVERY_STAFF_MEMBER,
    ],
    "LAB_TECHNICIAN": [
        "lab.queue.read",
        "lab.catalog.read",
        "lab.request.update.status",
        "lab.result.create",
        *_EVERY_STAFF_MEMBER,
    ],
    "PHARMACIST": [
        "inventory.drug.read",
        "inventory.drug.manage",
        "inventory.drug.update_stock",
        "prescription.read",
        "prescription.queue.read",
        "prescription.dispense",
        "medication.list.print",
        # operations
        "freecare.read",
        *_EVERY_STAFF_MEMBER,
    ],
}

_PERMISSION_SETS: Dict[str, FrozenSet[str]] = {role: frozenset(perms) for role, perms in ROLE_PERMISSIONS.items()}


def normalize_role(role: str | None) -> str:
    return (role or "").strip().upper().replace("-", "_")


def is_valid_role(role: str | None) -> bool:
    return normalize_role(role) in SYSTEM_ROLES


def permissions_for(role: str | None) -> list[str]:
    return ROLE_PERMISSIONS.get(normalize_role(role), [])


def has_permissions(role: str | None, *permissions: str) -> bool:
    granted = _PERMISSION_SETS.get(normalize_role(role), frozenset())
    return all(p in granted for p in permissions)
