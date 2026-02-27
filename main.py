from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import os
import time
import uuid
import traceback

# Import our custom modules
from parser import parse_pdf_to_markdown, classify_document
from extractor import extract_clinical_entities
from fhir_mapper import map_to_fhir_bundle
from output_handler import save_fhir_json, generate_mapping_excel

app = FastAPI(
    title="NHCX PDF-to-FHIR Microservice", 
    description="API to convert clinical PDFs to structured FHIR Bundles",
    version="1.0.0"
)

UPLOAD_DIR = "temp_uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


def _get_int_env(name: str, default: int) -> int:
    """Safely parse integer environment variables with fallback defaults."""
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        return int(raw_value)
    except ValueError:
        return default


@dataclass(frozen=True)
class AppSettings:
    """Environment-driven runtime settings for API hardening controls."""

    api_key: str | None
    max_upload_mb: int
    rate_limit_per_minute: int

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


SETTINGS = AppSettings(
    api_key=os.getenv("API_KEY"),
    max_upload_mb=_get_int_env("MAX_UPLOAD_MB", 25),
    rate_limit_per_minute=_get_int_env("RATE_LIMIT_PER_MINUTE", 30),
)


class InMemoryRateLimiter:
    """Simple fixed-window in-memory rate limiter keyed by client identifier."""

    def __init__(self, requests_per_window: int, window_seconds: int = 60) -> None:
        self.requests_per_window = requests_per_window
        self.window_seconds = window_seconds
        self.hits: dict[str, list[float]] = {}

    def allow(self, client_id: str) -> tuple[bool, int]:
        now = time.time()
        window_start = now - self.window_seconds
        client_hits = self.hits.get(client_id, [])
        client_hits = [hit for hit in client_hits if hit >= window_start]

        if len(client_hits) >= self.requests_per_window:
            retry_after_seconds = max(1, int(self.window_seconds - (now - client_hits[0])))
            self.hits[client_id] = client_hits
            return False, retry_after_seconds

        client_hits.append(now)
        self.hits[client_id] = client_hits
        return True, 0


RATE_LIMITER = InMemoryRateLimiter(requests_per_window=SETTINGS.rate_limit_per_minute)

class ParserDiagnostics(BaseModel):
    """Metadata from the PDF parsing stage."""
    file_size_bytes: int
    file_hash: str
    parse_duration_seconds: float
    retry_count: int
    markdown_length: int
    markdown_snapshot_path: str | None


class ExtractionDiagnostics(BaseModel):
    """Metadata from the LLM extraction stage."""
    model_name: str
    extraction_duration_seconds: float
    attempt_count: int
    validation_errors: list[str]
    raw_response_length: int
    extracted_entities_count: dict[str, int]


class ConversionResponse(BaseModel):
    filename: str
    document_type: str
    json_output_path: str
    excel_mapping_path: str
    parser_diagnostics: ParserDiagnostics
    extraction_diagnostics: ExtractionDiagnostics


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


def _get_client_id(request: Request) -> str:
    """Return a stable client identifier for rate limiting."""
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _enforce_api_key(request: Request) -> None:
    """Validate optional API key authentication when configured."""
    if not SETTINGS.api_key:
        return

    incoming_key = request.headers.get("x-api-key")
    if not incoming_key:
        raise HTTPException(
            status_code=401,
            detail={"message": "Missing API key in x-api-key header."},
        )

    if incoming_key != SETTINGS.api_key:
        raise HTTPException(
            status_code=403,
            detail={"message": "Invalid API key."},
        )


def _enforce_rate_limit(request: Request) -> None:
    """Apply in-memory request throttling by client id."""
    client_id = _get_client_id(request)
    allowed, retry_after_seconds = RATE_LIMITER.allow(client_id)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail={
                "message": "Rate limit exceeded.",
                "retry_after_seconds": retry_after_seconds,
                "limit_per_minute": SETTINGS.rate_limit_per_minute,
            },
        )


async def _save_upload_with_limit(file: UploadFile, destination_path: str) -> None:
    """Persist uploaded file while enforcing maximum file size."""
    total_size = 0
    chunk_size = 1024 * 1024

    with open(destination_path, "wb") as buffer:
        while True:
            chunk = await file.read(chunk_size)
            if not chunk:
                break

            total_size += len(chunk)
            if total_size > SETTINGS.max_upload_bytes:
                raise HTTPException(
                    status_code=413,
                    detail={
                        "message": "Uploaded file is too large.",
                        "max_upload_mb": SETTINGS.max_upload_mb,
                    },
                )

            buffer.write(chunk)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail
    if isinstance(detail, dict):
        message = str(detail.get("message", "Request failed."))
        details = detail
    else:
        message = str(detail)
        details = None

    payload = {
        "error": {
            "code": f"HTTP_{exc.status_code}",
            "message": message,
            "details": details,
        }
    }

    headers = None
    if isinstance(detail, dict) and "retry_after_seconds" in detail:
        headers = {"Retry-After": str(detail["retry_after_seconds"])}

    return JSONResponse(status_code=exc.status_code, content=payload, headers=headers)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    print(traceback.format_exc())
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected server error occurred.",
                "details": None,
            }
        },
    )


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Liveness probe endpoint."""
    return {"status": "ok", "service": app.title, "version": app.version}


@app.get("/ready")
async def readiness_check() -> dict[str, Any]:
    """Readiness probe endpoint with dependency/config checks."""
    checks = {
        "groq_api_key_configured": bool(os.getenv("GROQ_API_KEY")),
        "upload_dir_writable": os.path.isdir(UPLOAD_DIR) and os.access(UPLOAD_DIR, os.W_OK),
    }
    is_ready = all(checks.values())

    if not is_ready:
        raise HTTPException(
            status_code=503,
            detail={"message": "Service not ready.", "checks": checks},
        )

    return {"status": "ready", "checks": checks}

@app.post(
    "/api/v1/convert",
    response_model=ConversionResponse,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
async def process_document(request: Request, file: UploadFile = File(...)):
    _enforce_api_key(request)
    _enforce_rate_limit(request)

    if not file.filename:
        raise HTTPException(status_code=400, detail={"message": "Uploaded file must have a filename."})

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail={"message": "Only PDF files are supported."})
        
    temp_filepath = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}_{file.filename}")
    
    try:
        await _save_upload_with_limit(file, temp_filepath)
            
        # Stage 1: Parse Layout & Classify (with retry and metadata)
        markdown_content, parser_metadata = parse_pdf_to_markdown(temp_filepath)
        doc_type = classify_document(markdown_content)
        
        # Stage 2: Extract Entities via LLM (with validation and retry)
        extracted_entities, extraction_metadata = extract_clinical_entities(markdown_content, doc_type)
        
        # Stage 3: Map to FHIR Bundle
        fhir_payload = map_to_fhir_bundle(extracted_entities, doc_type)
        
        # Stage 4: Generate Output Files for Hackathon Submission
        json_path = save_fhir_json(fhir_payload, file.filename)
        excel_path = generate_mapping_excel(extracted_entities, fhir_payload, file.filename)
        
        return ConversionResponse(
            filename=file.filename,
            document_type=doc_type,
            json_output_path=json_path,
            excel_mapping_path=excel_path,
            parser_diagnostics=ParserDiagnostics(
                file_size_bytes=parser_metadata.file_size_bytes,
                file_hash=parser_metadata.file_hash,
                parse_duration_seconds=parser_metadata.parse_duration_seconds,
                retry_count=parser_metadata.retry_count,
                markdown_length=parser_metadata.markdown_length,
                markdown_snapshot_path=parser_metadata.markdown_snapshot_path,
            ),
            extraction_diagnostics=ExtractionDiagnostics(
                model_name=extraction_metadata.model_name,
                extraction_duration_seconds=extraction_metadata.extraction_duration_seconds,
                attempt_count=extraction_metadata.attempt_count,
                validation_errors=extraction_metadata.validation_errors,
                raw_response_length=extraction_metadata.raw_response_length,
                extracted_entities_count=extraction_metadata.extracted_entities_count,
            ),
        )
        
    except HTTPException:
        raise
    except Exception:
        print(traceback.format_exc())
        raise
        
    finally:
        await file.close()
        if os.path.exists(temp_filepath):
            os.remove(temp_filepath)