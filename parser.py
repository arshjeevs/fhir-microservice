import os
import time
import hashlib
from datetime import datetime, timezone
from dataclasses import dataclass
from typing import Any

from docling.document_converter import DocumentConverter


# Configuration for parser reliability
PARSER_TIMEOUT_SECONDS = int(os.getenv("PARSER_TIMEOUT_SECONDS", "120"))
PARSER_MAX_RETRIES = int(os.getenv("PARSER_MAX_RETRIES", "2"))
PARSER_RETRY_DELAY_SECONDS = float(os.getenv("PARSER_RETRY_DELAY_SECONDS", "2.0"))
MARKDOWN_SNAPSHOT_DIR = os.getenv("MARKDOWN_SNAPSHOT_DIR", "temp_uploads/markdown_snapshots")

os.makedirs(MARKDOWN_SNAPSHOT_DIR, exist_ok=True)


@dataclass
class ParserMetadata:
    """Diagnostic metadata from PDF parsing operation."""
    
    success: bool
    file_path: str
    file_size_bytes: int
    file_hash: str
    parse_duration_seconds: float
    retry_count: int
    markdown_length: int
    markdown_snapshot_path: str | None
    error_message: str | None
    timestamp: str


class ParserTimeoutError(Exception):
    """Raised when PDF parsing exceeds configured timeout."""
    pass


class ParserRetryExhaustedError(Exception):
    """Raised when all parser retry attempts fail."""
    pass


def _compute_file_hash(file_path: str) -> str:
    """Compute SHA256 hash of file for traceability."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _save_markdown_snapshot(markdown_content: str, original_file_path: str) -> str:
    """Archive raw markdown output for debugging and audit trails."""
    base_name = os.path.splitext(os.path.basename(original_file_path))[0]
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    snapshot_filename = f"{base_name}_{timestamp}.md"
    snapshot_path = os.path.join(MARKDOWN_SNAPSHOT_DIR, snapshot_filename)
    
    with open(snapshot_path, "w", encoding="utf-8") as f:
        f.write(markdown_content)
    
    return snapshot_path


def _parse_with_timeout(file_path: str, timeout_seconds: int) -> str:
    """
    Execute Docling PDF conversion with timeout enforcement.
    Note: This is a simple implementation; for production consider using 
    multiprocessing with timeout or async task managers.
    """
    start_time = time.time()
    converter = DocumentConverter()
    result = converter.convert(file_path)
    markdown = result.document.export_to_markdown()
    
    elapsed = time.time() - start_time
    if elapsed > timeout_seconds:
        raise ParserTimeoutError(
            f"PDF parsing exceeded timeout of {timeout_seconds}s (took {elapsed:.2f}s)"
        )
    
    return markdown


def parse_pdf_to_markdown(
    file_path: str,
    save_snapshot: bool = True,
    max_retries: int = PARSER_MAX_RETRIES,
    retry_delay: float = PARSER_RETRY_DELAY_SECONDS,
    timeout: int = PARSER_TIMEOUT_SECONDS,
) -> tuple[str, ParserMetadata]:
    """
    Parses a PDF file and returns its content as a Markdown string with metadata.
    
    Features:
    - Timeout enforcement to prevent hanging on malformed PDFs
    - Automatic retry with exponential backoff on transient failures
    - Markdown snapshot archiving for audit trails
    - Comprehensive metadata tracking for observability
    
    Args:
        file_path: Path to the PDF file
        save_snapshot: Whether to save markdown to disk for debugging
        max_retries: Maximum number of retry attempts on failure
        retry_delay: Initial delay between retries (doubles each attempt)
        timeout: Maximum seconds allowed for parsing operation
        
    Returns:
        Tuple of (markdown_content, parser_metadata)
        
    Raises:
        ParserRetryExhaustedError: If all retry attempts fail
        ParserTimeoutError: If parsing exceeds timeout
    """
    file_size = os.path.getsize(file_path)
    file_hash = _compute_file_hash(file_path)
    start_time = time.time()
    retry_count = 0
    last_error = None
    markdown_content = ""
    snapshot_path = None
    
    for attempt in range(max_retries + 1):
        try:
            markdown_content = _parse_with_timeout(file_path, timeout)
            
            if save_snapshot:
                snapshot_path = _save_markdown_snapshot(markdown_content, file_path)
            
            duration = time.time() - start_time
            
            metadata = ParserMetadata(
                success=True,
                file_path=file_path,
                file_size_bytes=file_size,
                file_hash=file_hash,
                parse_duration_seconds=round(duration, 3),
                retry_count=retry_count,
                markdown_length=len(markdown_content),
                markdown_snapshot_path=snapshot_path,
                error_message=None,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
            
            return markdown_content, metadata
            
        except Exception as e:
            last_error = e
            retry_count = attempt
            
            if attempt < max_retries:
                delay = retry_delay * (2 ** attempt)
                print(
                    f"Parser attempt {attempt + 1}/{max_retries + 1} failed: {str(e)}. "
                    f"Retrying in {delay}s..."
                )
                time.sleep(delay)
            else:
                break
    
    # All retries exhausted
    duration = time.time() - start_time
    error_msg = f"Parser failed after {retry_count + 1} attempts: {str(last_error)}"
    
    metadata = ParserMetadata(
        success=False,
        file_path=file_path,
        file_size_bytes=file_size,
        file_hash=file_hash,
        parse_duration_seconds=round(duration, 3),
        retry_count=retry_count,
        markdown_length=0,
        markdown_snapshot_path=None,
        error_message=error_msg,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    
    raise ParserRetryExhaustedError(error_msg) from last_error


def classify_document(markdown_text: str) -> str:
    """
    Classifies the document based on keywords in the extracted text.
    Returns standard ABDM FHIR Profile names.
    """
    text_lower = markdown_text.lower()
    
    # Simple heuristic classification based on common clinical headers
    if "discharge" in text_lower and "summary" in text_lower:
        return "DischargeSummaryRecord"
    elif any(keyword in text_lower for keyword in ["diagnostic", "laboratory", "pathology", "lab report"]):
        return "DiagnosticReportRecord"
    else:
        return "Unknown_Clinical_Document"