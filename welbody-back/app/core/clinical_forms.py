"""
The patient record beyond quick registration, as data.

Each section is defined once here. The API validates what is saved against it, and the web
app draws its forms from it (GET /records/forms), so a choice list is changed in one place.

Section fields:
  key, title          identity and heading
  scope               "patient" (kept across visits) or "visit" (one encounter / triage)
  kind                "form" (one set of answers) or "list" (many items: medicines, allergies...)
  edit, read          permissions: any one of them is enough
  group               where the section is shown: "visit", "patient" or "admin"
  item_label          for lists: which field names an item
  when                a hint for the screen: "female" or "child" sections are offered first
                      for those patients, but are never hidden

Field types: text, textarea, number, integer, date, time, datetime, select, multiselect, yesno.
  options             choices for select / multiselect
  options_from        {"field": other_key, "map": {value: [choices]}}: choices depend on another field
  show_if             {"field": other_key, "in": [values]}: only asked when the other answer matches
  suggestions         free text with suggested values
  min, max, unit      for numbers
  column              identification fields stored as real columns on the patient (searchable)
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from fastapi import HTTPException, status

YES_NO = ["Yes", "No"]
YES_NO_UNKNOWN = ["Yes", "No", "Unknown"]

# Permissions (granted in app/core/security.py)
READ = "record.read"              # clinical sections
INTAKE = "record.intake.edit"     # triage
CARE = "record.care.edit"         # doctors
ADMIN_READ = "record.admin.read"  # admin: identity, contacts, payment
ADMIN_EDIT = "record.admin.edit"

SEXES = ["Male", "Female", "Unknown"]
TRIAGE_CATEGORIES = ["Emergency", "Very Urgent", "Urgent", "Non-Urgent"]
TRIAGE_COLOURS = {"Emergency": "Red", "Very Urgent": "Orange", "Urgent": "Yellow", "Non-Urgent": "Green"}
TRIAGE_ACUITY = {"Emergency": 1, "Very Urgent": 2, "Urgent": 3, "Non-Urgent": 4}
CONSCIOUSNESS = ["Alert", "Responds to Voice", "Responds to Pain", "Unresponsive"]
MOBILITY = ["Walking", "Walks with help", "Stretcher / immobile"]

ENCOUNTER_STATUSES = [
    "Awaiting Triage", "Triage in Progress", "Triage Completed", "Awaiting Consultation",
    "Under Consultation", "Referred", "Admitted", "Discharged", "Transferred", "Left Without Being Seen",
]
OPEN_STATUSES = ["Awaiting Triage", "Triage in Progress", "Triage Completed", "Awaiting Consultation", "Under Consultation"]

DISPOSITIONS = [
    "Emergency/Resuscitation", "Emergency Department", "OPD", "Medical Department", "Surgical Department",
    "Maternity", "Paediatrics", "Observation Unit", "Admission", "Referral", "Transfer", "Discharged",
    "Left Before Assessment", "Left Without Being Seen", "Other",
]
# Where a disposition leaves the encounter.
DISPOSITION_STATUS = {
    "Admission": "Admitted", "Referral": "Referred", "Transfer": "Transferred", "Discharged": "Discharged",
    "Left Before Assessment": "Left Without Being Seen", "Left Without Being Seen": "Left Without Being Seen",
}

SIERRA_LEONE_DISTRICTS = [
    "Bo", "Bombali", "Bonthe", "Falaba", "Kailahun", "Kambia", "Karene", "Kenema", "Koinadugu", "Kono",
    "Moyamba", "Port Loko", "Pujehun", "Tonkolili", "Western Area Rural", "Western Area Urban",
]

SYMPTOMS = {
    "General": ["Fever", "Fatigue", "Weakness", "Weight Loss", "Chills", "Night Sweats"],
    "Respiratory": ["Cough", "Difficulty Breathing", "Chest Tightness", "Wheezing"],
    "Cardiovascular": ["Chest Pain", "Palpitations", "Fainting"],
    "Gastrointestinal": ["Abdominal Pain", "Vomiting", "Diarrhoea", "Constipation", "Loss of Appetite"],
    "Neurological": ["Headache", "Dizziness", "Convulsions", "Confusion", "Unconsciousness"],
    "Musculoskeletal": ["Joint Pain", "Back Pain", "Muscle Pain", "Swelling"],
    "Dermatological": ["Skin Rash", "Itching", "Wounds", "Burns", "Skin Infection"],
    "Urinary": ["Painful Urination", "Blood in Urine", "Difficulty Urinating"],
    "Obstetric": ["Vaginal Bleeding", "Labour Pain", "Reduced Fetal Movement"],
    "Other": ["Other"],
}

INVESTIGATIONS = {
    "Malaria Rapid Diagnostic Test (RDT)": ["Positive", "Negative", "Invalid"],
    "Random Blood Glucose": [],
    "Pregnancy Test": ["Positive", "Negative", "Invalid"],
    "Urine Dipstick": [],
    "Urinalysis": [],
    "Haemoglobin Test": [],
    "HIV Screening": ["Reactive", "Non-Reactive", "Invalid"],
    "Other Rapid Diagnostic Test": [],
    "Other": [],
}

MEDICAL_CONDITIONS = [
    "Hypertension", "Diabetes Mellitus", "Asthma", "Sickle Cell Disease", "Epilepsy", "Heart Disease",
    "Kidney Disease", "Liver Disease", "HIV", "Tuberculosis", "Cancer", "Previous Stroke", "Other",
    "None Known", "Unknown",
]

DANGER_SIGNS = [
    ("difficulty_breathing", "Difficulty breathing"),
    ("severe_bleeding", "Severe bleeding"),
    ("chest_pain", "Chest pain"),
    ("altered_consciousness", "Altered consciousness"),
    ("convulsions", "Convulsions"),
    ("severe_dehydration", "Severe dehydration"),
    ("severe_pain", "Severe pain"),
    ("signs_of_shock", "Signs of shock"),
    ("severe_injury", "Severe injury"),
    ("suspected_poisoning", "Suspected poisoning"),
]

PAEDIATRIC_DANGER_SIGNS = [
    "Unable to Drink or Breastfeed", "Vomits Everything", "Convulsions", "Lethargic or Unconscious",
    "Severe Respiratory Distress", "Other",
]

RELATIONSHIPS = ["Father", "Mother", "Husband", "Wife", "Son", "Daughter", "Brother", "Sister", "Guardian",
                 "Relative", "Friend", "Other"]
ROUTES = ["Oral", "Intravenous", "Intramuscular", "Subcutaneous", "Topical", "Inhalation", "Other"]
SEVERITY = ["Mild", "Moderate", "Severe", "Unable to Assess"]
PROGRESSION = ["Improving", "Worsening", "Unchanged", "Intermittent", "Unknown"]
INTERVENTION_TYPES = ["Oxygen Administration", "Wound Dressing", "Bleeding Control", "Intravenous Access",
                      "Fluid Administration", "First Aid", "Emergency Medication", "Pain Management",
                      "Resuscitation", "Other"]
DOCUMENT_TYPES = ["Referral Letter", "Previous Medical Record", "Laboratory Result", "Prescription",
                  "Identification Document", "Ambulance Report", "Patient Photograph", "Other"]


def f(key: str, label: str, type_: str = "text", **extra) -> dict:
    return {"key": key, "label": label, "type": type_, **extra}


def yes(key: str, label: str, **extra) -> dict:
    return f(key, label, "yesno", **extra)


def when_yes(field: str) -> dict:
    return {"field": field, "in": ["Yes"]}


SECTIONS: list[dict] = [
    # ---------------------------------------------------------------- this visit
    {
        "key": "visit", "title": "Arrival and visit", "scope": "visit", "kind": "form", "group": "visit",
        "edit": [INTAKE], "read": [READ],
        "fields": [
            f("arrival_date", "Arrival date", "date"),
            f("arrival_time", "Arrival time", "time"),
            f("arrival_type", "Arrival type", "select", options=[
                "Walk-in", "Ambulance", "Hospital Referral", "Clinic Referral", "Police-Assisted",
                "Family-Assisted", "Other"]),
            f("visit_type", "Visit type", "select", options=[
                "First Visit", "Follow-up", "Emergency", "Routine", "Scheduled Appointment"]),
            f("initial_service_point", "Initial service point", "select",
              options=["Emergency", "OPD", "Maternity", "Paediatrics", "Other"]),
            f("department", "Department"),
            f("accompanied_by", "Accompanied by", "select", options=[
                "Alone", "Parent", "Guardian", "Relative", "Friend", "Ambulance Personnel", "Police", "Other"]),
            yes("ambulance_arrival", "Arrived by ambulance"),
            f("ambulance_reference", "Ambulance reference number", show_if=when_yes("ambulance_arrival")),
            f("referral_source", "Referral source"),
            f("referring_facility", "Referring hospital / facility"),
            f("referring_person", "Referring person"),
        ],
    },
    {
        "key": "assessment", "title": "Triage assessment", "scope": "visit", "kind": "form", "group": "visit",
        "edit": [INTAKE], "read": [READ],
        "fields": [
            f("assessment_type", "Assessment type", "select", options=["Initial Assessment", "Reassessment"]),
            f("assessment_location", "Location", "select", options=[
                "Triage Room", "Emergency Unit", "OPD", "Maternity", "Paediatrics", "Other"]),
            f("presenting_complaint", "Presenting complaint", "textarea", full=True),
            f("secondary_complaints", "Secondary complaints", "textarea", full=True),
            f("onset_date", "Symptom onset date", "date"),
            f("onset_time", "Symptom onset time", "time"),
            f("duration", "Symptom duration"),
            f("progression", "Progression", "select", options=PROGRESSION),
            f("severity", "Severity", "select", options=SEVERITY),
            f("referred_by", "Referred by"),
            f("initial_impression", "Initial clinical impression", "textarea", full=True),
            f("general_appearance", "General appearance", "textarea"),
            f("observations", "General clinical observations", "textarea"),
            f("notes", "Assessment notes", "textarea", full=True),
        ],
    },
    {
        "key": "symptoms", "title": "Presenting symptoms", "scope": "visit", "kind": "list", "group": "visit",
        "edit": [INTAKE, CARE], "read": [READ], "item_label": "symptom",
        "fields": [
            f("category", "Category", "select", options=list(SYMPTOMS), required=True),
            f("symptom", "Symptom", "select", options_from={"field": "category", "map": SYMPTOMS}, required=True),
            f("other_symptom", "Describe", show_if={"field": "symptom", "in": ["Other"]}),
            f("severity", "Severity", "select", options=SEVERITY),
            f("duration", "Duration"),
            f("onset", "Onset", "select", options=["Sudden", "Gradual", "Unknown"]),
            f("location", "Location (body)"),
            f("progression", "Progression", "select", options=PROGRESSION[:4]),
            f("associated", "Associated symptoms"),
            f("notes", "Notes", "textarea", full=True),
        ],
    },
    {
        "key": "vitals", "title": "Vital signs", "scope": "visit", "kind": "form", "group": "visit",
        "edit": [INTAKE, CARE], "read": [READ],
        "fields": [
            f("temperature", "Temperature", "number", unit="°C", min=25, max=45),
            f("systolic", "Systolic BP", "integer", unit="mmHg", min=30, max=300),
            f("diastolic", "Diastolic BP", "integer", unit="mmHg", min=10, max=200),
            f("pulse", "Pulse", "integer", unit="bpm", min=10, max=300),
            f("respiratory_rate", "Respiratory rate", "integer", unit="/min", min=2, max=120),
            f("spo2", "Oxygen saturation (SpO₂)", "integer", unit="%", min=30, max=100),
            f("weight", "Weight", "number", unit="kg", min=0.3, max=400),
            f("height", "Height", "number", unit="cm", min=20, max=250),
            f("bmi", "BMI", "number", min=5, max=100, computed=True),
            f("blood_glucose", "Blood glucose", "number", min=0, max=1000),
            f("glucose_unit", "Glucose unit", "select", options=["mmol/L", "mg/dL"]),
            f("pain_score", "Pain score (0–10)", "integer", min=0, max=10),
            f("consciousness", "Consciousness (AVPU)", "select", options=CONSCIOUSNESS),
            f("mobility", "Mobility", "select", options=MOBILITY),
            yes("trauma", "Injury / trauma"),
            f("capillary_refill", "Capillary refill", "select",
              options=["≤2 Seconds", "Greater Than 2 Seconds", "Not Assessed"]),
            f("notes", "Observation notes", "textarea", full=True),
        ],
    },
    {
        "key": "danger_signs", "title": "Danger signs and risk", "scope": "visit", "kind": "form", "group": "visit",
        "edit": [INTAKE, CARE], "read": [READ],
        "fields": [
            *[yes(k, label) for k, label in DANGER_SIGNS],
            f("suicidal_risk", "Suicidal risk", "select", options=["Yes", "No", "Not Assessed", "Not Applicable"]),
            f("other", "Other danger signs", "textarea"),
            f("overall_risk", "Overall risk level", "select", options=["Low", "Moderate", "High", "Critical"]),
            f("notes", "Risk assessment notes", "textarea", full=True),
        ],
    },
    {
        "key": "classification", "title": "Triage classification", "scope": "visit", "kind": "form", "group": "visit",
        "edit": [INTAKE], "read": [READ],
        "fields": [
            f("scale", "Triage scale", "select", options=["SATS", "SLEWS", "Other"]),
            f("category", "Triage category", "select", options=TRIAGE_CATEGORIES, required=True),
            f("score", "Triage score (TEWS)", "integer", min=0, max=30),
            f("clinical_priority", "Clinical priority"),
            f("reason", "Classification reason", "textarea", full=True),
            yes("immediate_intervention", "Immediate intervention required"),
            yes("escalation", "Escalation required"),
            f("escalation_reason", "Escalation reason", "textarea", show_if=when_yes("escalation")),
            f("notes", "Classification notes", "textarea", full=True),
        ],
    },
    {
        "key": "pregnancy", "title": "Pregnancy and maternal assessment", "scope": "visit", "kind": "form",
        "group": "visit", "when": "female", "edit": [INTAKE, CARE], "read": [READ],
        "fields": [
            f("status", "Pregnancy status", "select",
              options=["Pregnant", "Not Pregnant", "Possibly Pregnant", "Unknown", "Not Applicable"]),
            *[dict(x, show_if={"field": "status", "in": ["Pregnant", "Possibly Pregnant"]}) for x in [
                f("gestation_weeks", "Gestational age (weeks)", "integer", min=0, max=45),
                f("gestation_days", "Gestational age (days)", "integer", min=0, max=6),
                f("gravida", "Gravida", "integer", min=0, max=30),
                f("para", "Para", "integer", min=0, max=30),
                f("abortions", "Abortion history", "integer", min=0, max=30),
                f("lmp", "Last menstrual period", "date"),
                f("edd", "Expected delivery date", "date"),
                f("anc_status", "Antenatal care", "select", options=["Registered", "Not Registered", "Unknown"]),
                yes("vaginal_bleeding", "Vaginal bleeding"),
                yes("abdominal_pain", "Abdominal pain"),
                f("labour_status", "Labour status", "select", options=[
                    "Not in Labour", "Suspected Labour", "Active Labour", "Delivery Imminent", "Postpartum", "Unknown"]),
                f("fetal_movement", "Fetal movement", "select",
                  options=["Normal", "Reduced", "Absent", "Unknown", "Not Applicable"]),
                f("maternal_bp", "Maternal blood pressure", placeholder="120/80"),
                f("maternal_temperature", "Maternal temperature", "number", unit="°C", min=25, max=45),
                f("maternal_pulse", "Maternal pulse", "integer", unit="bpm", min=10, max=300),
            ]],
            f("notes", "Maternal assessment notes", "textarea", full=True),
        ],
    },
    {
        "key": "paediatric", "title": "Paediatric assessment", "scope": "visit", "kind": "form", "group": "visit",
        "when": "child", "edit": [INTAKE, CARE], "read": [READ],
        "fields": [
            f("guardian_name", "Guardian name"),
            f("guardian_relationship", "Guardian relationship", "select", options=RELATIONSHIPS),
            f("guardian_phone", "Guardian phone"),
            f("feeding", "Feeding", "select",
              options=["Feeding Normally", "Reduced Feeding", "Unable to Feed", "Not Feeding"]),
            f("breastfeeding", "Breastfeeding", "select",
              options=["Exclusive", "Mixed Feeding", "Not Breastfeeding", "Not Applicable"]),
            f("immunisation", "Immunisation", "select",
              options=["Up to Date", "Partially Immunised", "Not Immunised", "Unknown"]),
            f("birth_history", "Birth history", "textarea"),
            f("birth_weight", "Birth weight", "number", unit="kg", min=0.3, max=8),
            f("dehydration", "Dehydration", "select", options=[
                "No Apparent Dehydration", "Some Dehydration", "Severe Dehydration", "Not Assessed"]),
            f("nutrition", "Nutritional status", "select", options=[
                "Normal", "Moderate Acute Malnutrition", "Severe Acute Malnutrition", "Not Assessed"]),
            f("convulsion_history", "Convulsion history", "select", options=YES_NO_UNKNOWN),
            f("danger_signs", "Danger signs", "multiselect", options=PAEDIATRIC_DANGER_SIGNS, full=True),
            f("notes", "Paediatric notes", "textarea", full=True),
        ],
    },
    {
        "key": "investigations", "title": "Preliminary investigations", "scope": "visit", "kind": "list",
        "group": "visit", "edit": [INTAKE, CARE], "read": [READ], "item_label": "test",
        "fields": [
            f("test", "Investigation", "select", options=list(INVESTIGATIONS), required=True),
            f("other_test", "Test name", show_if={"field": "test", "in": ["Other Rapid Diagnostic Test", "Other"]}),
            f("category", "Category"),
            f("status", "Status", "select", options=[
                "Requested", "Pending", "In Progress", "Completed", "Cancelled", "Unable to Perform"]),
            f("result", "Result", "select", options_from={"field": "test", "map": INVESTIGATIONS}),
            f("value", "Result value"),
            f("unit", "Unit"),
            f("reference_range", "Reference range"),
            f("specimen", "Specimen type"),
            f("ordered_by", "Ordered by"),
            f("performed_by", "Performed by"),
            f("ordered_at", "Ordered", "datetime"),
            f("performed_at", "Performed", "datetime"),
            f("result_at", "Result", "datetime"),
            f("notes", "Notes", "textarea", full=True),
        ],
    },
    {
        "key": "interventions", "title": "Immediate interventions", "scope": "visit", "kind": "list",
        "group": "visit", "edit": [INTAKE, CARE], "read": [READ], "item_label": "type",
        "fields": [
            f("type", "Intervention", "select", options=INTERVENTION_TYPES, required=True),
            f("description", "Description", "textarea", full=True),
            yes("medication_given", "Medication given"),
            f("medication_name", "Medication", show_if=when_yes("medication_given")),
            f("medication_dose", "Dose", show_if=when_yes("medication_given")),
            f("medication_route", "Route", "select", options=ROUTES, show_if=when_yes("medication_given")),
            yes("oxygen", "Oxygen given"),
            f("oxygen_flow", "Oxygen flow rate", unit="L/min", show_if=when_yes("oxygen")),
            yes("fluids", "Fluids given"),
            f("fluid_type", "Fluid type", show_if=when_yes("fluids")),
            yes("iv_access", "IV access established"),
            yes("wound_dressing", "Wound dressing"),
            yes("first_aid", "First aid"),
            yes("bleeding_control", "Bleeding control"),
            yes("resuscitation", "Resuscitation"),
            f("performed_at", "Date and time", "datetime"),
            f("performed_by", "Performed by"),
            f("response", "Response to intervention", "textarea"),
            f("notes", "Notes", "textarea"),
        ],
    },
    {
        "key": "reassessments", "title": "Reassessments", "scope": "visit", "kind": "list", "group": "visit",
        "edit": [INTAKE, CARE], "read": [READ], "item_label": "reason",
        "fields": [
            f("reason", "Reason", "select", required=True, options=[
                "Scheduled Reassessment", "Deteriorating Condition", "Improving Condition", "New Symptoms",
                "Clinician Request", "Other"]),
            f("temperature", "Temperature", "number", unit="°C", min=25, max=45),
            f("systolic", "Systolic BP", "integer", unit="mmHg", min=30, max=300),
            f("diastolic", "Diastolic BP", "integer", unit="mmHg", min=10, max=200),
            f("pulse", "Pulse", "integer", unit="bpm", min=10, max=300),
            f("respiratory_rate", "Respiratory rate", "integer", unit="/min", min=2, max=120),
            f("spo2", "SpO₂", "integer", unit="%", min=30, max=100),
            f("consciousness", "Consciousness (AVPU)", "select", options=CONSCIOUSNESS),
            f("pain_score", "Pain score (0–10)", "integer", min=0, max=10),
            f("condition", "Clinical condition", "select", options=["Improved", "Stable", "Deteriorating", "Critical"]),
            f("new_category", "New triage category", "select", options=TRIAGE_CATEGORIES),
            yes("escalation", "Escalation required"),
            f("notes", "Notes", "textarea", full=True),
        ],
    },
    {
        "key": "disposition", "title": "Disposition", "scope": "visit", "kind": "form", "group": "visit",
        "edit": [INTAKE, CARE], "read": [READ],
        "fields": [
            f("disposition", "Disposition", "select", options=DISPOSITIONS, required=True),
            f("destination_department", "Destination department"),
            f("destination_unit", "Destination unit"),
            f("waiting_priority", "Waiting priority", "select",
              options=["Immediate", "Very Urgent", "Urgent", "Non-Urgent"]),
            f("decided_at", "Date and time", "datetime"),
            f("reason", "Reason", "textarea", full=True),
            f("notes", "Notes", "textarea", full=True),
            f("authorised_by", "Authorised by"),
        ],
    },
    {
        "key": "referral", "title": "Referral or transfer", "scope": "visit", "kind": "form", "group": "visit",
        "edit": [INTAKE, CARE], "read": [READ],
        "fields": [
            f("referral_type", "Referral type", "select", options=["Internal", "External"], required=True),
            f("receiving_facility", "Receiving hospital / facility"),
            f("receiving_department", "Receiving department"),
            f("reason", "Reason", "textarea", full=True),
            f("clinical_summary", "Clinical summary", "textarea", full=True),
            f("treatment_given", "Treatment given", "textarea", full=True),
            f("transfer_mode", "Transfer mode", "select",
              options=["Ambulance", "Hospital Vehicle", "Private Vehicle", "Walking", "Other"]),
            yes("ambulance_required", "Ambulance required"),
            f("accompanying_staff", "Accompanying staff"),
            f("referral_date", "Date", "date"),
            f("referral_time", "Time", "time"),
            f("receiving_contact", "Receiving contact name"),
            f("receiving_phone", "Receiving contact number"),
            f("status", "Status", "select", options=[
                "Pending", "Approved", "Patient Transferred", "Patient Received", "Declined", "Cancelled"]),
            f("notes", "Notes", "textarea", full=True),
        ],
    },
    # ---------------------------------------------------------------- the patient (all visits)
    {
        "key": "identification", "title": "Identification", "scope": "patient", "kind": "form", "group": "patient",
        "edit": [INTAKE, ADMIN_EDIT], "read": [READ, ADMIN_READ],
        "fields": [
            f("identification_status", "Identification", "select", options=["Identified", "Unidentified"], column=True),
            f("first_name", "First name", column=True),
            f("middle_name", "Middle name", column=True),
            f("last_name", "Last name", column=True),
            f("sex", "Sex", "select", options=SEXES, column=True),
            f("date_of_birth", "Date of birth", "date", column=True),
            f("age", "Age", "integer", min=0, max=130, column=True),
            f("age_unit", "Age unit", "select", options=["Years", "Months", "Days"], column=True),
            f("patient_type", "Patient type", "select", options=["New Patient", "Returning Patient"], column=True),
            f("hospital_number", "Hospital patient number", column=True),
            f("card_number", "Hospital card number", column=True),
            f("phone", "Phone", column=True),
            f("alt_phone", "Alternative phone"),
            f("marital_status", "Marital status", "select",
              options=["Single", "Married", "Divorced", "Widowed", "Other"]),
            f("occupation", "Occupation"),
            f("nationality", "Nationality", suggestions=["Sierra Leonean"]),
            f("national_id", "National identification number"),
            f("district", "District", suggestions=SIERRA_LEONE_DISTRICTS),
            f("chiefdom", "Chiefdom"),
            f("town", "Town / village"),
            f("community", "Community"),
            f("address", "Residential address", "textarea", full=True, column=True),
        ],
    },
    {
        "key": "next_of_kin", "title": "Next of kin and emergency contact", "scope": "patient", "kind": "form",
        "group": "patient", "edit": [INTAKE, ADMIN_EDIT], "read": [READ, ADMIN_READ],
        "fields": [
            f("kin_name", "Next of kin name"),
            f("kin_relationship", "Relationship", "select", options=RELATIONSHIPS),
            f("kin_phone", "Phone"),
            f("kin_alt_phone", "Alternative phone"),
            f("kin_address", "Residential address", "textarea", full=True),
            yes("emergency_same_as_kin", "Emergency contact is the next of kin"),
            *[dict(x, show_if={"field": "emergency_same_as_kin", "in": ["No"]}) for x in [
                f("emergency_name", "Emergency contact name"),
                f("emergency_relationship", "Emergency contact relationship", "select", options=RELATIONSHIPS),
                f("emergency_phone", "Emergency contact phone"),
            ]],
        ],
    },
    {
        "key": "medical_history", "title": "Medical history", "scope": "patient", "kind": "form", "group": "patient",
        "edit": [INTAKE, CARE], "read": [READ],
        "fields": [
            f("has_history", "Previous medical history", "select", options=YES_NO_UNKNOWN),
            f("conditions", "Existing conditions", "multiselect", options=MEDICAL_CONDITIONS, full=True),
            f("other_conditions", "Other conditions", show_if={"field": "conditions", "in": ["Other"]}),
            f("surgeries", "Previous surgeries", "textarea"),
            f("admissions", "Previous hospital admissions", "textarea"),
            f("current_medications", "Current medications", "textarea"),
            f("previous_medications", "Previous medications", "textarea"),
            f("family_history", "Family medical history", "textarea"),
            f("similar_before", "Similar symptoms before", "select", options=YES_NO_UNKNOWN),
            f("notes", "Notes", "textarea", full=True),
        ],
    },
    {
        "key": "medications", "title": "Medication history", "scope": "patient", "kind": "list", "group": "patient",
        "edit": [INTAKE, CARE], "read": [READ], "item_label": "name",
        "fields": [
            f("name", "Medication", required=True),
            f("dose", "Dosage"),
            f("frequency", "Frequency"),
            f("route", "Route", "select", options=ROUTES),
            f("start_date", "Start date", "date"),
            f("end_date", "End date", "date"),
            f("status", "Status", "select", options=["Currently Taking", "Discontinued", "Completed", "Unknown"]),
            f("prescriber", "Prescribing clinician"),
            f("notes", "Notes", "textarea", full=True),
        ],
    },
    {
        "key": "allergies", "title": "Allergies", "scope": "patient", "kind": "list", "group": "patient",
        "edit": [INTAKE, CARE], "read": [READ], "item_label": "allergen",
        "fields": [
            f("allergen", "Allergen", required=True),
            f("type", "Type", "select", options=["Medication", "Food", "Latex", "Environmental", "Other", "Unknown"]),
            f("reaction", "Reaction"),
            f("severity", "Severity", "select", options=["Mild", "Moderate", "Severe", "Life-Threatening", "Unknown"]),
            f("status", "Status", "select", options=["Active", "Inactive", "Unconfirmed"]),
            f("recorded_on", "Date recorded", "date"),
            f("notes", "Notes", "textarea", full=True),
        ],
    },
    {
        "key": "administrative", "title": "Payment and administration", "scope": "patient", "kind": "form",
        "group": "admin", "edit": [INTAKE, ADMIN_EDIT], "read": [READ, ADMIN_READ],
        "fields": [
            f("payment_category", "Payment category", suggestions=["Cash", "Insurance", "Free Health Care", "Company", "Other"]),
            f("insurance_status", "Insurance", "select", options=["Insured", "Uninsured", "Unknown"]),
            f("insurance_provider", "Insurance provider", show_if={"field": "insurance_status", "in": ["Insured"]}),
            f("insurance_number", "Insurance number", show_if={"field": "insurance_status", "in": ["Insured"]}),
            yes("exempt", "Exempt from fees"),
            f("exemption_category", "Exemption category", show_if=when_yes("exempt"),
              suggestions=["Free Health Care (under 5)", "Pregnant / lactating woman", "Ebola survivor", "Staff", "Other"]),
            f("registration_fee", "Registration fee", "select", options=["Paid", "Unpaid", "Waived", "Not Applicable"]),
            f("notes", "Administrative notes", "textarea", full=True),
        ],
    },
]

BY_KEY: dict[str, dict] = {s["key"]: s for s in SECTIONS}
for _section in SECTIONS:
    _section["field_map"] = {fld["key"]: fld for fld in _section["fields"]}

MAX_TEXT = 500
MAX_LONG_TEXT = 4000
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME = re.compile(r"^\d{2}:\d{2}$")


def public_definition() -> list[dict]:
    """What the web app needs to draw the forms (no internal keys)."""
    return [{k: v for k, v in s.items() if k != "field_map"} for s in SECTIONS]


def section(key: str) -> dict:
    found = BY_KEY.get(key)
    if not found:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown record section")
    return found


def _invalid(errors: dict[str, str], sec: dict | None = None) -> HTTPException:
    """422 whose message names every wrong answer, e.g.
    "Check these answers: Temperature: must be at most 45 °C." The fields map lets a
    form show each problem next to its own question."""
    fmap = (sec or {}).get("field_map", {})
    parts = []
    for key, problem in errors.items():
        label = fmap[key]["label"] if key in fmap else key.replace("_", " ").capitalize()
        parts.append(f"{label}: {problem[:1].lower()}{problem[1:]}")
    where = f" in {sec['title'].lower()}" if sec else ""
    message = f"Check these answers{where}: " + "; ".join(parts) + "."
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                         detail={"message": message, "fields": errors})


def _shown(fld: dict, values: dict) -> bool:
    cond = fld.get("show_if")
    if not cond:
        return True
    other = values.get(cond["field"])
    if isinstance(other, list):
        return any(v in cond["in"] for v in other)
    return other in cond["in"]


def _choices(fld: dict, values: dict) -> list[str] | None:
    if "options" in fld:
        return fld["options"]
    src = fld.get("options_from")
    if src:
        return src["map"].get(values.get(src["field"]), [])
    return None


def _clean_value(fld: dict, value: Any, values: dict) -> Any:
    kind = fld["type"]
    if isinstance(value, str):
        value = value.strip()
    if value in (None, "", []):
        return None
    if kind in ("text", "textarea"):
        if not isinstance(value, (str, int, float)):
            raise ValueError("Enter text")
        value = str(value)
        limit = MAX_LONG_TEXT if kind == "textarea" else MAX_TEXT
        if len(value) > limit:
            raise ValueError(f"At most {limit} characters")
        return value
    if kind in ("number", "integer"):
        try:
            num = float(value)
        except (TypeError, ValueError):
            raise ValueError("Enter a number") from None
        if num != num:  # NaN
            raise ValueError("Enter a number")
        if kind == "integer":
            if num != int(num):
                raise ValueError("Enter a whole number")
            num = int(num)
        unit = f" {fld['unit']}" if fld.get("unit") else ""
        if fld.get("unit") == "°C" and 86 <= num <= 113:
            raise ValueError(f"{value} looks like °F; enter it in °C (normal is about 37)")
        if "min" in fld and num < fld["min"]:
            raise ValueError(f"Must be at least {fld['min']}{unit}")
        if "max" in fld and num > fld["max"]:
            raise ValueError(f"Must be at most {fld['max']}{unit}")
        return num
    if kind == "date":
        if not isinstance(value, str) or not _DATE.match(value):
            raise ValueError("Use the date picker (YYYY-MM-DD)")
        date.fromisoformat(value)
        return value
    if kind == "time":
        if not isinstance(value, str) or not _TIME.match(value):
            raise ValueError("Use HH:MM")
        hh, mm = (int(x) for x in value.split(":"))
        if hh > 23 or mm > 59:
            raise ValueError("Use HH:MM")
        return value
    if kind == "datetime":
        if not isinstance(value, str):
            raise ValueError("Enter a date and time")
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("Enter a date and time") from None
        return value[:32]
    if kind == "yesno":
        if value not in YES_NO:
            raise ValueError("Choose Yes or No")
        return value
    if kind == "select":
        choices = _choices(fld, values)
        if choices and value not in choices:
            raise ValueError("Choose one of the listed options")
        if not isinstance(value, str) or len(value) > MAX_TEXT:
            raise ValueError("Choose one of the listed options")
        return value
    if kind == "multiselect":
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ValueError("Choose from the list")
        choices = _choices(fld, values) or []
        bad = [v for v in value if v not in choices]
        if bad:
            raise ValueError("Choose from the list")
        return list(dict.fromkeys(value))
    raise ValueError("Unsupported field")


def clean(sec: dict, data: Any) -> dict:
    """Validate answers against a section. Unknown keys are refused; answers to questions
    that are not asked (show_if) are dropped; blanks are dropped."""
    if not isinstance(data, dict):
        raise _invalid({"_": "Send the answers as an object"}, sec)
    unknown = [k for k in data if k not in sec["field_map"]]
    if unknown:
        raise _invalid({k: "Unknown field" for k in unknown}, sec)
    values = {k: (v.strip() if isinstance(v, str) else v) for k, v in data.items()}
    out: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for fld in sec["fields"]:
        key = fld["key"]
        if fld.get("computed"):
            continue
        if not _shown(fld, values):
            continue
        try:
            value = _clean_value(fld, values.get(key), values)
        except ValueError as exc:
            errors[key] = str(exc)
            continue
        if value is None:
            if fld.get("required"):
                errors[key] = "Required"
            continue
        out[key] = value
    if (sec["key"] == "vitals" and "diastolic" not in errors and "systolic" in out
            and "diastolic" in out and out["diastolic"] >= out["systolic"]):
        errors["diastolic"] = "Must be lower than the systolic pressure"
    if errors:
        raise _invalid(errors, sec)
    return out


def triage_colour(category: str | None) -> str | None:
    return TRIAGE_COLOURS.get(category or "")


def triage_priority(category: str | None) -> str | None:
    """The older routine/urgent/emergency priority used by the lab and the lists."""
    return {"Emergency": "emergency", "Very Urgent": "urgent", "Urgent": "urgent",
            "Non-Urgent": "routine"}.get(category or "")
