"""
Features the Super Admin can switch off for one hospital.

The server enforces this in one place (`get_current_user`, app/core/dependencies.py): a request
to a path that belongs to a switched-off feature is refused. The app also hides those pages.
Switching a feature off never deletes anything: switch it on again and the data is there.

What a hospital always keeps: patients, triage, consultations, prescriptions, reading results,
the patient record, care assignments, staff accounts, departments, security and the audit log.
"""
import re
from typing import Iterable, NamedTuple, Optional


class Feature(NamedTuple):
    key: str
    name: str
    description: str
    pattern: Optional[str] = None      # paths it owns (matched from the start)
    methods: Optional[str] = None      # only these methods ("POST"); None: all


FEATURES: tuple[Feature, ...] = (
    Feature("appointments", "Appointments", "Booking and today's list.", r"/appointments"),
    Feature("lab", "Laboratory", "Ordering tests, the lab queue and the test list. Past results stay readable.",
            r"/lab-technician|/lab-catalog"),
    Feature("pharmacy", "Pharmacy and stock",
            "Dispensing, drug and supply stock, stock forecast. Doctors can still prescribe.",
            r"/pharmacy(?!/formulary)|/inventory|/stock"),
    Feature("wards", "Wards, beds and handover", "Bed board, admissions, handover notes.", r"/wards|/handover"),
    Feature("rota", "Rota and leave", "Shifts, attendance, swaps, leave requests.", r"/rota|/leave"),
    Feature("tasks", "Tasks", "Reminders and tasks for colleagues.", r"/tasks"),
    Feature("announcements", "Announcements", "Notices to staff.", r"/announcements"),
    Feature("training", "Training courses", "Courses, quizzes and certificates.", r"/training"),
    Feature("credentials", "Licences and training records", "Licence expiry and staff certificates.", r"/credentials"),
    Feature("free_care", "Free Health Care", "Enrolment and claims.", r"/free-care"),
    Feature("equipment", "Equipment", "Equipment list, faults and services.", r"/equipment"),
    Feature("id_cards", "Staff ID cards", "Printing cards and signing in with a card.", r"/admin/badges|/auth/badge-login"),
    Feature("feedback", "Staff feedback", "Complaints and suggestions to the admin.", r"/feedback"),
    Feature("data_export", "Data export", "Excel, CSV and FHIR downloads.", r"/admin/export|/fhir"),
    Feature("sms", "Text messages (SMS)", "Texts to patients and staff. Each one costs money."),
)
BY_KEY = {f.key: f for f in FEATURES}

_RULES = [(f.key, re.compile(rf"(?:{f.pattern})(?:/|$)"), f.methods) for f in FEATURES if f.pattern]
# Ordering a test sits under the doctor's paths; reading earlier results there stays allowed.
_RULES.append(("lab", re.compile(r"/doctor/patients/[^/]+/lab-requests(?:/|$)"), "POST"))


def parse(stored: Optional[str]) -> list[str]:
    """The stored comma-separated list, without keys this version does not know."""
    return [k for k in (stored or "").split(",") if k in BY_KEY]


def store(keys: Iterable[str]) -> str:
    wanted = set(keys)
    return ",".join(f.key for f in FEATURES if f.key in wanted)


def blocked_by(path: str, method: str, disabled: Iterable[str]) -> Optional[Feature]:
    """The switched-off feature this request belongs to, if any."""
    off = set(disabled)
    if not off:
        return None
    for key, pattern, only in _RULES:
        if key in off and pattern.match(path) and (only is None or method == only):
            return BY_KEY[key]
    return None
