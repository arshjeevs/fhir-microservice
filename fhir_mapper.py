import uuid
from datetime import datetime, timezone
from schemas import ClinicalExtraction

def generate_urn() -> str:
    """Helper to generate standard FHIR URNs for bundle references."""
    return f"urn:uuid:{uuid.uuid4()}"


def _safe_text(value: object) -> str | None:
    """Return trimmed string for scalar values, otherwise None."""
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        cleaned = str(value).strip()
        return cleaned if cleaned else None
    return None


def _safe_list_of_dicts(value: object) -> list[dict]:
    """Return list of dict objects; ignore invalid entries."""
    if not isinstance(value, list):
        return []
    return [entry for entry in value if isinstance(entry, dict)]


def _sanitize_conditions(value: object) -> list[dict]:
    """Keep only valid condition dictionaries with non-empty condition_name."""
    sanitized = []
    for entry in _safe_list_of_dicts(value):
        condition_name = _safe_text(entry.get("condition_name"))
        if not condition_name:
            continue
        sanitized.append({
            "condition_name": condition_name,
            "status": _safe_text(entry.get("status")) or "active",
        })
    return sanitized


def _sanitize_medications(value: object) -> list[dict]:
    """Keep only valid medication dictionaries with non-empty medication_name."""
    sanitized = []
    for entry in _safe_list_of_dicts(value):
        medication_name = _safe_text(entry.get("medication_name"))
        if not medication_name:
            continue
        sanitized.append({
            "medication_name": medication_name,
            "dosage": _safe_text(entry.get("dosage")),
            "frequency": _safe_text(entry.get("frequency")),
        })
    return sanitized


def _sanitize_observations(value: object) -> list[dict]:
    """Keep valid observation dictionaries and coerce missing required text safely."""
    sanitized = []
    for entry in _safe_list_of_dicts(value):
        sanitized.append({
            "test_name": _safe_text(entry.get("test_name")) or "Unknown Test",
            "value": _safe_text(entry.get("value")) or "N/A",
            "unit": _safe_text(entry.get("unit")),
            "reference_range": _safe_text(entry.get("reference_range")),
        })
    return sanitized


def _is_valid_fhir_date(value: str | None) -> bool:
    """Validate YYYY-MM-DD date format for FHIR date fields."""
    if not value:
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def _normalize_fhir_datetime(value: str | None) -> str | None:
    """Return FHIR-compatible dateTime if valid, else None."""
    if not value:
        return None

    cleaned = value.strip().replace("Z", "+00:00")

    try:
        datetime.fromisoformat(cleaned)
        return cleaned
    except ValueError:
        if _is_valid_fhir_date(cleaned):
            return f"{cleaned}T00:00:00+00:00"
        return None


def _coerce_extraction_model(extracted_data: dict) -> ClinicalExtraction:
    """Best-effort conversion of extraction payload into ClinicalExtraction model."""
    try:
        return ClinicalExtraction(**extracted_data)
    except Exception:
        fallback_source = extracted_data if isinstance(extracted_data, dict) else {}

        sanitized_payload = {
            "patient_name": _safe_text(fallback_source.get("patient_name")),
            "patient_id": _safe_text(fallback_source.get("patient_id")),
            "patient_gender": _safe_text(fallback_source.get("patient_gender")),
            "patient_age": _safe_text(fallback_source.get("patient_age")),
            "patient_dob": _safe_text(fallback_source.get("patient_dob")),
            "provider_name": _safe_text(fallback_source.get("provider_name")),
            "hospital_name": _safe_text(fallback_source.get("hospital_name")),
            "admission_date": _safe_text(fallback_source.get("admission_date")),
            "discharge_date": _safe_text(fallback_source.get("discharge_date")),
            "chief_complaints": _sanitize_conditions(fallback_source.get("chief_complaints")),
            "medications": _sanitize_medications(fallback_source.get("medications")),
            "lab_results": _sanitize_observations(fallback_source.get("lab_results")),
        }

        try:
            return ClinicalExtraction(**sanitized_payload)
        except Exception:
            return ClinicalExtraction()

def map_to_fhir_bundle(extracted_data: dict, doc_type: str) -> dict:
    """
    Transforms extracted clinical JSON into an NHCX/ABDM compliant FHIR R4 Bundle.
    """
    # Convert dict back to Pydantic model with fallback coercion
    data = _coerce_extraction_model(extracted_data)
    
    # Generate ISO 8601 timestamp with proper timezone format (colon in offset)
    timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', '+00:00')
    
    # 1. Initialize empty list for entries correctly
    entries = []
    
    # 2. Generate core IDs
    patient_urn = generate_urn()
    composition_urn = generate_urn()
    claim_urn = generate_urn()
    organization_urn = generate_urn() if data.hospital_name else None
    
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

    if data.patient_gender:
        gender_map = {
            "male": "male",
            "m": "male",
            "female": "female",
            "f": "female",
            "other": "other",
        }
        patient_resource["gender"] = gender_map.get(str(data.patient_gender).lower(), "unknown")

    if _is_valid_fhir_date(data.patient_dob):
        patient_resource["birthDate"] = data.patient_dob

    if data.patient_age:
        patient_resource["extension"] = [{
            "url": "http://hl7.org/fhir/StructureDefinition/patient-age",
            "valueString": data.patient_age
        }]
        
    entries.append({"fullUrl": patient_urn, "resource": patient_resource})

    if organization_urn:
        organization_resource = {
            "resourceType": "Organization",
            "id": organization_urn.replace("urn:uuid:", ""),
            "name": data.hospital_name,
        }
        entries.append({"fullUrl": organization_urn, "resource": organization_resource})
    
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
        "author": [{"display": data.provider_name or "Extracted via GenAI Microservice"}],
        "section": []
    }

    admission_datetime = _normalize_fhir_datetime(data.admission_date)
    discharge_datetime = _normalize_fhir_datetime(data.discharge_date)
    if admission_datetime or discharge_datetime:
        composition_resource["event"] = [{
            "period": {
                "start": admission_datetime or timestamp,
                "end": discharge_datetime or admission_datetime or timestamp,
            }
        }]

    if organization_urn:
        composition_resource["custodian"] = {"reference": organization_urn}
    
    # 5. Map Chief Complaints to Condition Resources
    if data.chief_complaints:
        condition_refs = []
        for complaint in data.chief_complaints:
            try:
                if not complaint.condition_name:
                    continue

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
            except Exception:
                continue
            
        # Attach section to composition
        if condition_refs:
            composition_resource["section"].append({
                "title": "Chief Complaints",
                "code": {"coding": [{"system": "http://snomed.info/sct", "code": "422843007", "display": "Chief complaint section"}]},
                "entry": condition_refs
            })

    # 6. Map Lab Results to Observation Resources
    if data.lab_results:
        observation_refs = []
        for obs in data.lab_results:
            try:
                obs_test_name = _safe_text(getattr(obs, "test_name", None)) or "Unknown Test"
                obs_value = _safe_text(getattr(obs, "value", None)) or "N/A"
                obs_unit = _safe_text(getattr(obs, "unit", None)) or ""
                obs_value_display = f"{obs_value} {obs_unit}".strip()

                obs_urn = generate_urn()
                obs_resource = {
                    "resourceType": "Observation",
                    "id": obs_urn.replace("urn:uuid:", ""),
                    "text": {
                        "status": "generated",
                        "div": f"<div xmlns='http://www.w3.org/1999/xhtml'><p>{obs_test_name}: {obs_value_display}</p></div>"
                    },
                    "status": "final",
                    "subject": {"reference": patient_urn},
                    "code": {"text": obs_test_name},
                    "effectiveDateTime": timestamp,
                    "performer": [{"display": "Clinical Laboratory"}],
                    "valueString": obs_value_display
                }

                obs_reference_range = _safe_text(getattr(obs, "reference_range", None))
                if obs_reference_range:
                    obs_resource["referenceRange"] = [{"text": obs_reference_range}]

                entries.append({"fullUrl": obs_urn, "resource": obs_resource})
                observation_refs.append({"reference": obs_urn})
            except Exception:
                continue
            
        if observation_refs:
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
        "provider": {"display": data.provider_name or data.hospital_name or "Extracted Hospital Provider"},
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