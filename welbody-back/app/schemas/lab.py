"""
Laboratory schemas for Pydantic validation
"""
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import List, Optional
from datetime import datetime
from enum import Enum

class TestStatus(str, Enum):
    REQUESTED = "requested"
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"

class TestPriority(str, Enum):
    ROUTINE = "routine"
    URGENT = "urgent"
    EMERGENCY = "emergency"

class LabRequestCreateRequest(BaseModel):
    test_type_id: Optional[int] = Field(None, description="ID of a test in the lab catalog (preferred)")
    test_type: Optional[str] = Field(None, max_length=100, description="Free-text test name, when not in the catalog")
    test_description: Optional[str] = Field(None, description="Test description")
    test_code: Optional[str] = Field(None, description="Test code")
    priority: TestPriority = Field(default=TestPriority.ROUTINE)
    clinical_indication: Optional[str] = Field(None, description="Clinical indication")
    relevant_patient_history: Optional[str] = Field(None, description="Relevant patient history")
    doctor_name: Optional[str] = Field(None, description="Requesting doctor's name")
    doctor_specialty: Optional[str] = Field(None, description="Doctor's specialty")
    expected_completion_date: Optional[datetime] = Field(None, description="Expected completion date")

    @model_validator(mode="after")
    def needs_a_test(self):
        if self.test_type_id is None and not (self.test_type or "").strip():
            raise ValueError("Choose a test from the catalog (test_type_id) or give test_type")
        return self

class LabRequestBatchCreateRequest(BaseModel):
    """Several tests ordered together: one lab request is created per test."""
    test_type_ids: List[int] = Field(default_factory=list, max_length=40, description="Tests from the lab catalog")
    other_tests: List[str] = Field(default_factory=list, max_length=10, description="Free-text tests not in the catalog")
    priority: TestPriority = Field(default=TestPriority.ROUTINE)
    clinical_indication: Optional[str] = Field(None, max_length=2000)
    relevant_patient_history: Optional[str] = Field(None, max_length=2000)

    @model_validator(mode="after")
    def needs_tests(self):
        self.test_type_ids = list(dict.fromkeys(self.test_type_ids))
        self.other_tests = [t.strip()[:100] for t in self.other_tests if t and t.strip()]
        if not self.test_type_ids and not self.other_tests:
            raise ValueError("Choose at least one test")
        return self

class LabRequestUpdateRequest(BaseModel):
    priority: Optional[TestPriority] = None
    status: Optional[TestStatus] = None
    clinical_indication: Optional[str] = None
    relevant_patient_history: Optional[str] = None
    expected_completion_date: Optional[datetime] = None

class LabRequestResponse(BaseModel):
    id: int
    request_id: str
    patient_id: str
    doctor_name: str
    doctor_specialty: Optional[str]
    test_type: str
    test_description: Optional[str]
    test_code: Optional[str]
    priority: TestPriority
    status: TestStatus
    clinical_indication: Optional[str]
    relevant_patient_history: Optional[str]
    requested_date: datetime
    expected_completion_date: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class LabResultCreateRequest(BaseModel):
    request_id: str = Field(..., description="Lab request ID")
    result_data: Optional[str] = Field(None, description="Detailed result data")
    result_numeric: Optional[float] = Field(None, description="Numeric result value")
    result_unit: Optional[str] = Field(None, description="Unit of measurement")
    reference_range: Optional[str] = Field(None, description="Reference range")
    normal_range: Optional[str] = Field(None, description="Normal range")
    interpretation: Optional[str] = Field(None, description="Interpretation of results")
    abnormal_flag: Optional[str] = Field(None, description="Normal/Abnormal/Critical")
    comments: Optional[str] = Field(None, description="Additional comments")
    technician_name: Optional[str] = Field(None, description="Technician's name")
    lab_name: Optional[str] = Field(None, description="Laboratory name")

    @field_validator("*", mode="before")
    @classmethod
    def _blank_is_empty(cls, v):
        # The result form sends "" for fields left empty.
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

class LabResultResponse(BaseModel):
    id: int
    result_id: str
    request_id: str
    patient_id: str
    test_type: str
    result_status: TestStatus
    result_data: Optional[str]
    result_numeric: Optional[float]
    result_unit: Optional[str]
    reference_range: Optional[str]
    normal_range: Optional[str]
    interpretation: Optional[str]
    abnormal_flag: Optional[str]
    comments: Optional[str]
    technician_name: Optional[str]
    lab_name: Optional[str]
    result_date: datetime
    completed_date: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class LabQueueItem(LabRequestResponse):
    """A request in the lab queue; completed ones carry their result."""
    result: Optional[LabResultResponse] = None
