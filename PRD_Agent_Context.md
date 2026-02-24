# Product Requirements Document (PRD): GenAI Clinical PDF-to-FHIR Microservice

## 1. Project Overview & Real Objective

**The Real Objective:**
In the Indian healthcare ecosystem, under the Ayushman Bharat Digital Mission (ABDM) and the National Health Claims Exchange (NHCX), hospitals must submit medical evidence (Discharge Summaries and Diagnostic Reports) as highly structured Fast Healthcare Interoperability Resources (FHIR R4) data for insurance claim processing and pre-authorizations.

Currently, hospitals generate this data as unstructured PDFs, which requires manual, error-prone data entry to convert into FHIR format. **The objective of this project is to build an open-source, GenAI-powered microservice that automatically ingests unstructured clinical PDFs, extracts critical medical entities (diagnoses, labs, medications) while maintaining spatial layout, and natively transforms them into strict, NRCeS-validated FHIR R4 Bundles.**

By eliminating manual data abstraction, this microservice accelerates NHCX onboarding for hospitals and Health Management Information System (HMIS) vendors.

## 2. Core Tech Stack

* **Backend Framework:** Python with `FastAPI`
* **Package Manager:** `uv`
* **PDF Ingestion & Layout Analysis:** `Docling` (preserves reading order and table structures as Markdown)
* **LLM Inference:** `Groq API` running `llama-3.3-70b-versatile` (Temperature = 0.0 for deterministic JSON output)
* **Data Validation:** `Pydantic` (Schema enforcement)
* **FHIR Validation:** Standalone Java `HAPI FHIR Validator CLI` (Java 17) testing against the official Indian ABDM profile (`ndhm.in#6.5.0`)
* **Output Generation:** `pandas` and `openpyxl` (for generating Hackathon-mandated traceability Excel sheets)

## 3. System Architecture Workflow

1. **Ingestion:** The FastAPI endpoint receives a PDF.
2. **Parsing:** Docling converts the PDF to Markdown, preserving complex table structures (crucial for lab reports).
3. **Extraction:** The Markdown is injected into a Groq LLM prompt bound by a strict Pydantic JSON schema.
4. **Transformation:** The extracted JSON entities are mapped to standard FHIR objects (`Patient`, `Condition`, `Observation`, `Composition`, `Claim`) using precise SNOMED CT and LOINC terminology codes.
5. **Packaging & Output:** The objects are wrapped in a FHIR `Bundle` (`type: collection`). The system outputs the FHIR JSON file and an Excel Mapping Sheet detailing the data provenance.

---

## 4. Current State: What Has Been Done So Far

The project has successfully passed through 4 primary developmental stages. **The core pipeline is fully functional and successfully passes strict official FHIR validation.**

Here is what the codebase currently handles and the specific bugs that have been permanently resolved:

### Stage 1: Project Setup & Document Ingestion (`main.py`, `parser.py`)

* **Implemented:** FastAPI server with a `POST /api/v1/convert` endpoint.
* **Implemented:** `docling` integration to parse PDFs into layout-aware Markdown.
* **Implemented:** A heuristic classifier that reads the Markdown to determine if the document is a `DischargeSummaryRecord` or a `DiagnosticReportRecord`.

### Stage 2: LLM Extraction Engine (`extractor.py`, `schemas.py`)

* **Implemented:** Pydantic schemas defining exactly what to extract (`ClinicalExtraction`, `Condition`, `Observation`, `Medication`).
* **Implemented:** Groq API integration using `llama-3.3-70b-versatile` with JSON-mode enforcement.
* *Resolved Bug:* Handled Pydantic schema default list factories `Field(default_factory=list)` to prevent validation crashes when entities are missing in the PDF.
* *Resolved Bug:* Fixed the Groq API response parsing to correctly access `response.choices.message.content`.

### Stage 3: FHIR Transformation (`fhir_mapper.py`)

* **Implemented:** A complex mapping function that translates the Pydantic JSON into a compliant FHIR `Bundle`.
* **Implemented:** Dynamic generation of `urn:uuid:` references to securely link resources (e.g., linking a `Condition` to the `Composition.section`).
* *Resolved Bug:* Fixed severe syntax issues involving empty Python lists and dictionary key assignments.

### Stage 4: Output Generation & NRCeS Validation (`output_handler.py`, Terminal)

* **Implemented:** Pandas script to generate a structured `.xlsx` mapping sheet proving data traceability (PDF Field -> Extracted Value -> FHIR Resource -> FHIR Path) as required by the hackathon jury.
* **Implemented:** Clean file naming conventions removing spaces and special characters for CLI compatibility.
* **Implemented & Passed:** Local validation using the official Java HAPI FHIR CLI (`validator_cli.jar`) against the `ndhm.in#6.5.0` profile.
* *Resolved FHIR Strict Errors:*
* Configured timestamp formats to strict FHIR standards (`+00:00` instead of `%z` `+0000`).
* Hardcoded exact SNOMED CT display names required by NRCeS (e.g., Code `721981007` MUST be exactly `"Diagnostic studies report"`).
* Ensured the `Claim` resource contains the mandatory `insurance` array even if empty.

---

## 5. Directory Structure

The current working directory looks like this:
fhir-microservice/
├──.env                    # Contains GROQ_API_KEY
├── pyproject.toml          # uv dependency management
├── main.py                 # FastAPI application and routing
├── parser.py               # PDF ingestion and Docling layout analysis
├── schemas.py              # Pydantic data structures
├── extractor.py            # Groq API LLM prompting logic
├── fhir_mapper.py          # Python dict mapping to FHIR R4 schemas
├── output_handler.py       # JSON saving and Pandas Excel generation
├── validator_cli.jar       # HAPI FHIR validation engine (Java)
├── temp_uploads/           # Temporary storage for incoming PDFs
└── NHA001_Output/          # Final output folder for JSON bundles and Excel sheets

## 6. Next Steps for the Agent

The core pipeline is stable and mathematically validated. The agent should now focus on "production-ready" polishing and hackathon submission requirements:

1. **Robust Error Handling:** Add `try/except` blocks inside the `fhir_mapper.py` to prevent the entire pipeline from crashing if the LLM hallucinates an unexpected data type.
2. **Extended Extraction:** Expand the Pydantic schemas to capture more nuanced data from the PDFs (e.g., patient demographics, hospital/provider details, dates of admission/discharge) and map them to the FHIR bundle.
3. **Code Modularization / Cleanup:** Ensure all functions have proper docstrings and type hinting for readability.
4. **Submission Preparation (README & Video):** Draft the comprehensive `README.md` required by the hackathon (detailing architecture, setup instructions, and open-source libraries used). Prepare a script for the end-to-end video demonstration.

This is the PRD for this project