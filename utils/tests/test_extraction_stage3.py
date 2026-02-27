#!/usr/bin/env python3
"""Validation test for Stage 3 extraction robustness improvements."""

import sys
from extractor import extract_clinical_entities, ExtractionError, ExtractionValidationError
from schemas import ClinicalExtraction

def test_extraction_with_sample():
    """Test the enhanced extractor with sample markdown."""
    
    # Sample markdown that should extract properly
    sample_markdown = """
# Discharge Summary

Patient Name: John Doe
Patient ID: P123456
Date: 2024-01-15

## Chief Complaints
- Fever for 3 days
- Cough with productive sputum

## Medications Prescribed
1. Paracetamol 500mg - TID (thrice daily)
2. Azithromycin 500mg - OD (once daily)

## Laboratory Investigations
| Test Name | Value | Unit | Reference Range |
|-----------|-------|------|----------------|
| Hemoglobin | 13.2 | g/dL | 12-16 g/dL |
| WBC Count | 11,500 | cells/μL | 4000-11000 cells/μL |
| ESR | 25 | mm/hr | 0-20 mm/hr |

## Diagnosis
1. Upper Respiratory Tract Infection (current)
2. Mild Anemia (resolved)
"""
    
    print("Testing enhanced extractor with sample discharge summary")
    print("-" * 60)
    
    try:
        extracted_dict, metadata = extract_clinical_entities(
            markdown_text=sample_markdown,
            doc_type="DischargeSummaryRecord"
        )
        
        print("✓ Extraction succeeded")
        print(f"  Model: {metadata.model_name}")
        print(f"  Duration: {metadata.extraction_duration_seconds}s")
        print(f"  Attempts: {metadata.attempt_count}")
        print(f"  Response length: {metadata.raw_response_length:,} chars")
        print(f"  Validation errors: {len(metadata.validation_errors)}")
        
        print(f"\n  Extracted entities:")
        print(f"    - Patient name: {extracted_dict.get('patient_name')}")
        print(f"    - Patient ID: {extracted_dict.get('patient_id')}")
        print(f"    - Chief complaints: {metadata.extracted_entities_count.get('chief_complaints', 0)}")
        print(f"    - Medications: {metadata.extracted_entities_count.get('medications', 0)}")
        print(f"    - Lab results: {metadata.extracted_entities_count.get('lab_results', 0)}")
        
        # Validate the schema worked correctly
        validated = ClinicalExtraction(**extracted_dict)
        print(f"\n✓ Pydantic validation passed")
        
        # Show some extracted data
        if validated.chief_complaints:
            print(f"\n  First complaint: {validated.chief_complaints[0].condition_name}")
            print(f"    Status: {validated.chief_complaints[0].status}")
        
        if validated.medications:
            print(f"\n  First medication: {validated.medications[0].medication_name}")
            print(f"    Dosage: {validated.medications[0].dosage}")
            print(f"    Frequency: {validated.medications[0].frequency}")
        
        if validated.lab_results:
            print(f"\n  First lab result: {validated.lab_results[0].test_name}")
            print(f"    Value: {validated.lab_results[0].value}")
            print(f"    Unit: {validated.lab_results[0].unit}")
            print(f"    Reference: {validated.lab_results[0].reference_range}")
        
        print(f"\n  Timestamp: {metadata.timestamp}")
        
        return 0
        
    except ExtractionValidationError as e:
        print(f"✗ Validation failed: {e}")
        return 1
        
    except ExtractionError as e:
        print(f"✗ Extraction failed: {e}")
        return 1
        
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return 1


def test_schema_validation():
    """Test that schema validators catch bad data."""
    print("\n" + "=" * 60)
    print("Testing schema validation with edge cases")
    print("-" * 60)
    
    from schemas import Condition, Medication, Observation
    from pydantic import ValidationError
    
    # Test 1: Empty condition name should fail
    try:
        Condition(condition_name="")
        print("✗ Empty condition name validation failed")
        return 1
    except ValidationError:
        print("✓ Empty condition name correctly rejected")
    
    # Test 2: Status coercion should work
    try:
        cond = Condition(condition_name="Fever", status="Current")
        assert cond.status == "active", f"Expected 'active', got '{cond.status}'"
        print("✓ Status coercion works (Current -> active)")
    except Exception as e:
        print(f"✗ Status coercion failed: {e}")
        return 1
    
    # Test 3: Empty medication name should fail
    try:
        Medication(medication_name="   ")
        print("✗ Empty medication name validation failed")
        return 1
    except ValidationError:
        print("✓ Empty medication name correctly rejected")
    
    # Test 4: Empty test name should fail
    try:
        Observation(test_name="", value="10")
        print("✗ Empty test name validation failed")
        return 1
    except ValidationError:
        print("✓ Empty test name correctly rejected")
    
    # Test 5: Whitespace trimming should work
    try:
        obs = Observation(test_name="  Hemoglobin  ", value="  13.2  ")
        assert obs.test_name == "Hemoglobin", f"Expected 'Hemoglobin', got '{obs.test_name}'"
        assert obs.value == "13.2", f"Expected '13.2', got '{obs.value}'"
        print("✓ Whitespace trimming works correctly")
    except Exception as e:
        print(f"✗ Whitespace trimming failed: {e}")
        return 1
    
    print("\n✓ All schema validation tests passed")
    return 0


if __name__ == "__main__":
    result1 = test_extraction_with_sample()
    result2 = test_schema_validation()
    sys.exit(max(result1, result2))
