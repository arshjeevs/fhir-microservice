from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Any


class Condition(BaseModel):
    """Represents a clinical condition, diagnosis, or chief complaint."""
    
    condition_name: str = Field(description="The name of the disease, diagnosis, or chief complaint")
    status: Optional[str] = Field(default="active", description="E.g., active, resolved, historic")
    
    @field_validator('condition_name', mode='before')
    @classmethod
    def validate_condition_name(cls, v: Any) -> str:
        if v is None:
            raise ValueError("Condition name cannot be None")
        if not str(v).strip():
            raise ValueError("Condition name cannot be empty")
        return str(v).strip()
    
    @field_validator('status')
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return "active"
        allowed_statuses = ["active", "resolved", "historic", "inactive"]
        v_lower = v.lower().strip()
        if v_lower not in allowed_statuses:
            # Attempt to coerce common variations
            status_map = {
                "current": "active",
                "past": "historic",
                "previous": "historic",
                "completed": "resolved",
            }
            return status_map.get(v_lower, "active")
        return v_lower


class Medication(BaseModel):
    """Represents a medication with dosage and frequency information."""
    
    medication_name: str
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    
    @field_validator('medication_name', mode='before')
    @classmethod
    def validate_medication_name(cls, v: Any) -> str:
        if v is None:
            raise ValueError("Medication name cannot be None")
        if not str(v).strip():
            raise ValueError("Medication name cannot be empty")
        return str(v).strip()


class Observation(BaseModel):
    """Represents a laboratory test observation with value and reference range."""
    
    test_name: str = Field(description="Name of the laboratory test")
    value: str = Field(description="The numerical or qualitative result")
    unit: Optional[str] = Field(default=None, description="The unit of measurement if available")
    reference_range: Optional[str] = Field(default=None, description="Normal range if provided")
    
    @field_validator('test_name', mode='before')
    @classmethod
    def validate_test_name(cls, v: Any) -> str:
        if v is None:
            return "Unknown Test"
        if not str(v).strip():
            raise ValueError("Test name cannot be empty")
        return str(v).strip()
    
    @field_validator('value', mode='before')
    @classmethod
    def validate_value(cls, v: Any) -> str:
        if v is None:
            return "N/A"
        if not str(v).strip():
            return "N/A"
        return str(v).strip()


class ClinicalExtraction(BaseModel):
    """Main extraction schema for clinical documents with validation."""
    
    patient_name: Optional[str] = None
    patient_id: Optional[str] = None
    patient_gender: Optional[str] = None
    patient_age: Optional[str] = None
    patient_dob: Optional[str] = None
    provider_name: Optional[str] = None
    hospital_name: Optional[str] = None
    admission_date: Optional[str] = None
    discharge_date: Optional[str] = None
    chief_complaints: List[Condition] = Field(default_factory=list)
    medications: List[Medication] = Field(default_factory=list)
    lab_results: List[Observation] = Field(default_factory=list)
    
    @field_validator('patient_name')
    @classmethod
    def validate_patient_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        return v.strip()
    
    @field_validator('patient_id')
    @classmethod
    def validate_patient_id(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        return v.strip()

    @field_validator(
        'patient_gender',
        'patient_age',
        'patient_dob',
        'provider_name',
        'hospital_name',
        'admission_date',
        'discharge_date',
    )
    @classmethod
    def validate_optional_text_fields(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        return str(v).strip()


class ExtractionMetadata(BaseModel):
    """Diagnostic metadata from LLM extraction operation."""
    
    success: bool
    model_name: str
    extraction_duration_seconds: float
    attempt_count: int
    validation_errors: List[str]
    raw_response_length: int
    extracted_entities_count: dict[str, int]
    timestamp: str