import uuid
from datetime import datetime, timezone
from schemas import ClinicalExtraction

def generate_urn() -> str:
    """Helper to generate standard FHIR URNs for bundle references."""
    return f"urn:uuid:{uuid.uuid4()}"

def map_to_fhir_bundle(extracted_data: dict, doc_type: str) -> dict:
    """
    Transforms extracted clinical JSON into an NHCX/ABDM compliant FHIR R4 Bundle.
    """
    # Convert dict back to Pydantic model for easy dot-notation access
    data = ClinicalExtraction(**extracted_data)
    
    # Generate ISO 8601 timestamp with proper timezone format (colon in offset)
    timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', '+00:00')
    
    # 1. Initialize empty list for entries correctly
    entries = []
    
    # 2. Generate core IDs
    patient_urn = generate_urn()
    composition_urn = generate_urn()
    claim_urn = generate_urn()
    
    # 3. Build Patient Resource
    patient_name_text = data.patient_name if data.patient_name else "Unknown Patient"
    patient_resource = {
        "resourceType": "Patient",
        "id": patient_urn.replace("urn:uuid:", ""),
        "text": {
            "status": "generated",
            "div": f"<div xmlns='http://www.w3.org/1999/xhtml'><p>{patient_name_text}</p></div>"
        },
        "name": [{"text": patient_name_text}],
    }
    if data.patient_id:
        patient_resource["identifier"] = [{"value": data.patient_id}]
        
    entries.append({"fullUrl": patient_urn, "resource": patient_resource})
    
    # 4. Build Composition Resource (The Document itself)
    doc_snomed_code = "373942005" if doc_type == "DischargeSummaryRecord" else "721981007"
    doc_snomed_display = "Discharge Summary" if doc_type == "DischargeSummaryRecord" else "Diagnostic studies report"
    doc_title = "Discharge Summary" if doc_type == "DischargeSummaryRecord" else "Diagnostic Report"
    
    composition_resource = {
        "resourceType": "Composition",
        "id": composition_urn.replace("urn:uuid:", ""),
        "text": {
            "status": "generated",
            "div": f"<div xmlns='http://www.w3.org/1999/xhtml'><h1>{doc_title}</h1></div>"
        },
        "status": "final",
        "type": {
            "coding": [{
                "system": "http://snomed.info/sct",
                "code": doc_snomed_code,
                "display": doc_snomed_display
            }]
        },
        "subject": {"reference": patient_urn},
        "date": timestamp,
        "title": doc_title,
        "author": [{"display": "Extracted via GenAI Microservice"}],
        "section": []
    }
    
    # 5. Map Chief Complaints to Condition Resources
    if data.chief_complaints:
        condition_refs = []
        for complaint in data.chief_complaints:
            cond_urn = generate_urn()
            cond_resource = {
                "resourceType": "Condition",
                "id": cond_urn.replace("urn:uuid:", ""),
                "text": {
                    "status": "generated",
                    "div": f"<div xmlns='http://www.w3.org/1999/xhtml'><p>Condition: {complaint.condition_name}</p></div>"
                },
                "subject": {"reference": patient_urn},
                "code": {"text": complaint.condition_name},
                "clinicalStatus": {
                    "coding": [{
                        "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                        "code": "active",
                        "display": "Active"
                    }]
                }
            }
            entries.append({"fullUrl": cond_urn, "resource": cond_resource})
            condition_refs.append({"reference": cond_urn})
            
        # Attach section to composition
        composition_resource["section"].append({
            "title": "Chief Complaints",
            "code": {"coding": [{"system": "http://snomed.info/sct", "code": "422843007", "display": "Chief complaint section"}]},
            "entry": condition_refs
        })

    # 6. Map Lab Results to Observation Resources
    if data.lab_results:
        observation_refs = []
        for obs in data.lab_results:
            obs_urn = generate_urn()
            obs_value_display = f"{obs.value} {obs.unit if obs.unit else ''}".strip()
            obs_resource = {
                "resourceType": "Observation",
                "id": obs_urn.replace("urn:uuid:", ""),
                "text": {
                    "status": "generated",
                    "div": f"<div xmlns='http://www.w3.org/1999/xhtml'><p>{obs.test_name}: {obs_value_display}</p></div>"
                },
                "status": "final",
                "subject": {"reference": patient_urn},
                "code": {"text": obs.test_name},
                "effectiveDateTime": timestamp,
                "performer": [{"display": "Clinical Laboratory"}],
                "valueString": obs_value_display
            }
            if obs.reference_range:
                # Corrected the assignment to a dictionary key
                obs_resource["referenceRange"] = [{"text": obs.reference_range}]
                
            entries.append({"fullUrl": obs_urn, "resource": obs_resource})
            observation_refs.append({"reference": obs_urn})
            
        composition_resource["section"].append({
            "title": "Investigations",
            "code": {
                "coding": [{
                    "system": "http://snomed.info/sct",
                    "code": "371530004",
                    "display": "Clinical consultation report"
                }]
            },
            "entry": observation_refs
        })
        
    entries.append({"fullUrl": composition_urn, "resource": composition_resource})

    # 7. Build the NHCX Claim Resource
    claim_resource = {
        "resourceType": "Claim",
        "id": claim_urn.replace("urn:uuid:", ""),
        "text": {
            "status": "generated",
            "div": "<div xmlns='http://www.w3.org/1999/xhtml'><p>Preauthorization Claim</p></div>"
        },
        "status": "active",
        "type": {
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/claim-type",
                "code": "institutional",
                "display": "Institutional"
            }]
        },
        "use": "preauthorization", 
        "patient": {"reference": patient_urn},
        "created": timestamp,
        "provider": {"display": "Extracted Hospital Provider"},
        "priority": {
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/processpriority",
                "code": "normal",
                "display": "Normal"
            }]
        },
        "insurance": [{
            "sequence": 1,
            "focal": True,
            "coverage": {"display": "Primary Insurance Coverage"}
        }]
    }
    entries.append({"fullUrl": claim_urn, "resource": claim_resource})

    # 8. Package everything into a Collection Bundle
    fhir_bundle = {
        "resourceType": "Bundle",
        "id": str(uuid.uuid4()),
        "type": "collection",
        "timestamp": timestamp,
        "entry": entries
    }
    
    return fhir_bundle