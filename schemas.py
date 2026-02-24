from pydantic import BaseModel, Field
from typing import List, Optional

class Condition(BaseModel):
    condition_name: str = Field(description="The name of the disease, diagnosis, or chief complaint")
    status: Optional[str] = Field(default="active", description="E.g., active, resolved, historic")

class Medication(BaseModel):
    medication_name: str
    dosage: Optional[str] = None
    frequency: Optional[str] = None

class Observation(BaseModel):
    test_name: str = Field(description="Name of the laboratory test")
    value: str = Field(description="The numerical or qualitative result")
    unit: Optional[str] = Field(default=None, description="The unit of measurement if available")
    reference_range: Optional[str] = Field(default=None, description="Normal range if provided")

class ClinicalExtraction(BaseModel):
    patient_name: Optional[str] = None
    patient_id: Optional[str] = None
    chief_complaints: List[Condition] = Field(default_factory=list)
    medications: List[Medication] = Field(default_factory=list)
    lab_results: List[Observation] = Field(default_factory=list)