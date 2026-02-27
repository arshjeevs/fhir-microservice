#!/usr/bin/env python3
"""Test that None values in LLM responses are handled gracefully."""

from schemas import ClinicalExtraction, Observation, Condition, Medication
from pydantic import ValidationError

def test_none_value_in_observation():
    """Test that None values in lab results are converted to N/A."""
    print("Testing None handling in Observation.value...")
    
    # This is what the LLM returned that caused the error
    raw_data = {
        "patient_name": "Test Patient",
        "patient_id": "TEST123",
        "chief_complaints": [],
        "medications": [],
        "lab_results": [
            {
                "test_name": "Hemoglobin",
                "value": "13.2",
                "unit": "g/dL",
                "reference_range": "12-16"
            },
            {
                "test_name": "WBC",
                "value": "8500",
                "unit": "cells/μL"
            },
            {
                "test_name": "Platelet Count",
                "value": None,  # This is what caused the error
                "unit": "cells/μL"
            }
        ]
    }
    
    try:
        extraction = ClinicalExtraction(**raw_data)
        print(f"✓ Validation passed with None value")
        print(f"  Lab result 3 value: '{extraction.lab_results[2].value}'")
        
        assert extraction.lab_results[2].value == "N/A", f"Expected 'N/A', got '{extraction.lab_results[2].value}'"
        print(f"✓ None was correctly converted to 'N/A'")
        
        return 0
    except ValidationError as e:
        print(f"✗ Validation failed: {e}")
        return 1
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        return 1


def test_none_test_name():
    """Test that None in test_name gets converted to placeholder."""
    print("\nTesting None handling in Observation.test_name...")
    
    raw_data = {
        "patient_name": "Test Patient",
        "patient_id": "TEST123",
        "chief_complaints": [],
        "medications": [],
        "lab_results": [
            {
                "test_name": None,
                "value": "123",
            }
        ]
    }
    
    try:
        extraction = ClinicalExtraction(**raw_data)
        print(f"✓ Validation passed with None test_name")
        print(f"  Test name: '{extraction.lab_results[0].test_name}'")
        
        assert extraction.lab_results[0].test_name == "Unknown Test"
        print(f"✓ None test_name was converted to 'Unknown Test'")
        
        return 0
    except ValidationError as e:
        print(f"✗ Validation failed: {e}")
        return 1


def test_empty_string_value():
    """Test that empty strings in value are converted to N/A."""
    print("\nTesting empty string handling in Observation.value...")
    
    raw_data = {
        "patient_name": "Test Patient",
        "patient_id": "TEST123",
        "chief_complaints": [],
        "medications": [],
        "lab_results": [
            {
                "test_name": "Some Test",
                "value": "   ",  # Whitespace only
            }
        ]
    }
    
    try:
        extraction = ClinicalExtraction(**raw_data)
        print(f"✓ Validation passed with empty string value")
        print(f"  Value: '{extraction.lab_results[0].value}'")
        
        assert extraction.lab_results[0].value == "N/A"
        print(f"✓ Empty string was converted to 'N/A'")
        
        return 0
    except ValidationError as e:
        print(f"✗ Validation failed: {e}")
        return 1


def test_condition_rejects_none():
    """Conditions should reject None (they're critical data)."""
    print("\nTesting that Condition.condition_name rejects None...")
    
    raw_data = {
        "patient_name": "Test Patient",
        "patient_id": "TEST123",
        "chief_complaints": [
            {
                "condition_name": None,
                "status": "active"
            }
        ],
        "medications": [],
        "lab_results": []
    }
    
    try:
        extraction = ClinicalExtraction(**raw_data)
        print(f"✗ Validation should have rejected None condition_name")
        return 1
    except ValidationError as e:
        print(f"✓ Correctly rejected None condition_name")
        print(f"  Error: {e.errors()[0]['msg']}")
        return 0


if __name__ == "__main__":
    results = [
        test_none_value_in_observation(),
        test_none_test_name(),
        test_empty_string_value(),
        test_condition_rejects_none(),
    ]
    
    print("\n" + "=" * 60)
    passed = sum(1 for r in results if r == 0)
    total = len(results)
    print(f"Results: {passed}/{total} tests passed")
    
    import sys
    sys.exit(0 if all(r == 0 for r in results) else 1)
