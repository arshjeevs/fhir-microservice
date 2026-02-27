import os
import json
import time
from datetime import datetime, timezone
from typing import Any
from dotenv import load_dotenv
from groq import Groq
from pydantic import ValidationError
from schemas import ClinicalExtraction, ExtractionMetadata

# Load environment variables from the.env file
load_dotenv()

# Initialize the Groq client
client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

# Configuration for extraction robustness
EXTRACTION_MODEL = os.getenv("EXTRACTION_MODEL", "llama-3.3-70b-versatile")
EXTRACTION_MAX_RETRIES = int(os.getenv("EXTRACTION_MAX_RETRIES", "3"))
EXTRACTION_RETRY_DELAY_SECONDS = float(os.getenv("EXTRACTION_RETRY_DELAY_SECONDS", "1.5"))
EXTRACTION_TEMPERATURE = float(os.getenv("EXTRACTION_TEMPERATURE", "0.0"))


class ExtractionError(Exception):
    """Raised when extraction fails after all retries."""
    pass


class ExtractionValidationError(Exception):
    """Raised when LLM output fails Pydantic schema validation."""
    pass


def _validate_and_coerce(raw_json: dict) -> ClinicalExtraction:
    """
    Validate raw JSON against Pydantic schema with helpful error messages.
    Applies automatic coercion and cleaning where possible.
    """
    try:
        # Pydantic will validate and coerce using field_validators
        validated = ClinicalExtraction(**raw_json)
        return validated
    except ValidationError as e:
        error_details = []
        for err in e.errors():
            field = ".".join(str(x) for x in err["loc"])
            msg = err["msg"]
            error_details.append(f"{field}: {msg}")
        
        raise ExtractionValidationError(
            f"Schema validation failed: {'; '.join(error_details)}"
        ) from e


def _call_llm_with_retry(
    prompt: str,
    max_retries: int,
    retry_delay: float,
    model: str,
    temperature: float,
) -> tuple[str, int]:
    """
    Call Groq LLM with automatic retry on transient failures.
    Returns (response_content, attempt_count).
    """
    last_error = None
    
    for attempt in range(max_retries + 1):
        try:
            response = client.chat.completions.create(
                messages=[{"role": "user", "content": prompt}],
                model=model,
                temperature=temperature,
                response_format={"type": "json_object"},
            )
            
            content = response.choices[0].message.content
            if not content or not content.strip():
                raise ExtractionError("LLM returned empty response")
            
            return content, attempt + 1
            
        except Exception as e:
            last_error = e
            if attempt < max_retries:
                delay = retry_delay * (2 ** attempt)
                print(
                    f"Extraction attempt {attempt + 1}/{max_retries + 1} failed: {str(e)}. "
                    f"Retrying in {delay}s..."
                )
                time.sleep(delay)
            else:
                break
    
    raise ExtractionError(
        f"LLM extraction failed after {max_retries + 1} attempts: {str(last_error)}"
    ) from last_error


def extract_clinical_entities(
    markdown_text: str,
    doc_type: str,
    max_retries: int = EXTRACTION_MAX_RETRIES,
    retry_delay: float = EXTRACTION_RETRY_DELAY_SECONDS,
    model: str = EXTRACTION_MODEL,
    temperature: float = EXTRACTION_TEMPERATURE,
) -> tuple[dict, ExtractionMetadata]:
    """
    Extracts structured clinical entities from markdown using LLM with robust error handling.
    
    Features:
    - Automatic retry with exponential backoff on LLM failures
    - Strict Pydantic schema validation with auto-coercion
    - Comprehensive metadata tracking for observability
    - Graceful degradation on validation errors
    
    Args:
        markdown_text: Parsed document content in Markdown format
        doc_type: Document classification (e.g., DiagnosticReportRecord)
        max_retries: Maximum retry attempts on LLM or JSON parsing failures
        retry_delay: Initial delay between retries (doubles each attempt)
        model: Groq model name for extraction
        temperature: LLM temperature (0.0 for deterministic extraction)
        
    Returns:
        Tuple of (extracted_dict, extraction_metadata)
        
    Raises:
        ExtractionError: If all retry attempts fail
        ExtractionValidationError: If LLM output fails schema validation
    """
    start_time = time.time()
    validation_errors = []
    attempt_count = 0
    raw_response = ""
    
    prompt = f"""
You are an expert clinical data extractor. Your job is to read the following medical document 
and extract the data strictly adhering to the requested JSON schema.

Document Type: {doc_type}

Document Text:
{markdown_text}

Extract the data and return ONLY a valid JSON object matching this exact schema:
{ClinicalExtraction.model_json_schema()}

CRITICAL INSTRUCTIONS:
- Return only valid JSON, no markdown formatting or code blocks
- For missing or unavailable string values, use empty string "" NOT null/None
- For missing optional fields, omit them entirely or use null
- For required string fields (test_name, value, condition_name, medication_name), ALWAYS provide a string value
- Arrays should be [] if no data is found, never null
- If a lab test value is truly not available, use the string "Not Available" instead of null
- Be precise with extracted values - do not hallucinate data that isn't in the document
- Also extract, when present: patient_gender, patient_age, patient_dob, provider_name, hospital_name, admission_date, discharge_date
"""
    
    try:
        # Step 1: Call LLM with retry logic
        raw_response, attempt_count = _call_llm_with_retry(
            prompt=prompt,
            max_retries=max_retries,
            retry_delay=retry_delay,
            model=model,
            temperature=temperature,
        )
        
        print(f"LLM Response (attempt {attempt_count}): {raw_response[:500]}...")  # Debug output
        
        # Step 2: Parse JSON
        try:
            extracted_json = json.loads(raw_response)
        except json.JSONDecodeError as e:
            raise ExtractionError(f"Invalid JSON from LLM: {str(e)}") from e
        
        # Step 3: Validate and coerce using Pydantic
        try:
            validated_extraction = _validate_and_coerce(extracted_json)
            extracted_dict = validated_extraction.model_dump()
        except ExtractionValidationError as e:
            validation_errors.append(str(e))
            # For now, re-raise; in future could implement fallback/partial success
            raise
        
        # Step 4: Build success metadata
        duration = time.time() - start_time
        
        entity_counts = {
            "chief_complaints": len(extracted_dict.get("chief_complaints", [])),
            "medications": len(extracted_dict.get("medications", [])),
            "lab_results": len(extracted_dict.get("lab_results", [])),
            "demographics_present": sum(
                1
                for field_name in ["patient_gender", "patient_age", "patient_dob"]
                if extracted_dict.get(field_name)
            ),
            "care_context_present": sum(
                1
                for field_name in ["provider_name", "hospital_name", "admission_date", "discharge_date"]
                if extracted_dict.get(field_name)
            ),
        }
        
        metadata = ExtractionMetadata(
            success=True,
            model_name=model,
            extraction_duration_seconds=round(duration, 3),
            attempt_count=attempt_count,
            validation_errors=[],
            raw_response_length=len(raw_response),
            extracted_entities_count=entity_counts,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        
        return extracted_dict, metadata
        
    except (ExtractionError, ExtractionValidationError) as e:
        # Build failure metadata
        duration = time.time() - start_time
        validation_errors.append(str(e))
        
        metadata = ExtractionMetadata(
            success=False,
            model_name=model,
            extraction_duration_seconds=round(duration, 3),
            attempt_count=attempt_count if attempt_count > 0 else 1,
            validation_errors=validation_errors,
            raw_response_length=len(raw_response),
            extracted_entities_count={},
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        
        raise ExtractionError(
            f"Extraction failed: {str(e)}"
        ) from e