"""Which columns are encrypted at rest (app/core/crypto.py). Used by the models and by
migration 0006, which encrypts rows written before encryption was turned on."""

ENCRYPTED_COLUMNS: dict[str, tuple[str, ...]] = {
    "consultations": (
        "chief_complaint", "history_of_present_illness", "physical_examination", "assessment",
        "diagnosis", "differential_diagnosis", "treatment_plan", "care_notes", "findings", "observations",
    ),
    "lab_requests": ("clinical_indication", "relevant_patient_history"),
    "lab_results": ("result_data", "interpretation", "comments"),
    "patients": ("allergies", "notes"),
    "triage": ("vital_signs", "assessment_notes"),
    "care_activities": ("observations", "findings", "vital_signs_recorded", "notes_for_next_shift"),
    "prescriptions": ("clinical_indication",),
    "appointments": ("reason", "notes"),
}
