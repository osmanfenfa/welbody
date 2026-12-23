from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

class PatientRegistrationRequest(BaseModel):
    """Quick (emergency-first) registration: who, why, how sick. The rest of the record is
    completed later through /records."""
    first_name: Optional[str] = None
    middle_name: Optional[str] = None
    last_name: Optional[str] = None
    identification_status: Optional[str] = None   # Identified / Unidentified
    age: Optional[int] = None
    age_unit: Optional[str] = None
    sex: Optional[str] = None
    arrival_type: Optional[str] = None
    visit_type: Optional[str] = None
    danger_signs: Optional[dict] = None           # clinical_forms "danger_signs" answers
    vitals: Optional[dict] = None                 # clinical_forms "vitals" answers
    category: Optional[str] = None                # Emergency / Very Urgent / Urgent / Non-Urgent
    classification_reason: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    allergies: Optional[str] = None
    complaints: Optional[str] = None
    vital_signs: Optional[dict] = None
    triage_notes: Optional[str] = None
    priority: Optional[str] = None
    officer_name: Optional[str] = None
    patient_notes: Optional[str] = None
    notes: Optional[str] = None  # alias for patient_notes

class PatientUpdateRequest(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    patient_notes: Optional[str] = None
    complaints: Optional[str] = None
    vital_signs: Optional[dict] = None
    triage_notes: Optional[str] = None
    priority: Optional[str] = None
    officer_name: Optional[str] = None

class TriageDataResponse(BaseModel):
    triage_id: str
    encounter_number: Optional[str] = None
    status: Optional[str] = None
    category: Optional[str] = None
    colour: Optional[str] = None
    acuity: Optional[int] = None
    tews: Optional[int] = None
    nurse_name: Optional[str] = None
    priority: Optional[str] = None
    complaints: Optional[str] = None
    vital_signs: Optional[dict] = None
    triage_notes: Optional[str] = None
    created_at: datetime

class PatientRecordResponse(BaseModel):
    patient_id: str
    first_name: str
    middle_name: Optional[str] = None
    last_name: Optional[str] = None
    age: Optional[int] = None
    age_unit: Optional[str] = None
    identification_status: Optional[str] = None
    hospital_number: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    allergies: Optional[str] = None
    patient_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    latest_triage: Optional[TriageDataResponse] = None
    
class PatientDemography(BaseModel):
    patient_id: str
    first_name: str
    last_name: Optional[str] = None
    gender: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    patient_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    latest_triage: Optional[TriageDataResponse] = None

class PatientRegistrationResponse(PatientRecordResponse):
    id_card_url: str = Field(description="GET this URL to print/download patient card")
    suggestion: Optional[dict] = None

class PatientListResponse(BaseModel):
    total: int
    patients: list[PatientRecordResponse]
