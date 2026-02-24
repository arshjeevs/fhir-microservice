import os
from docling.document_converter import DocumentConverter

def parse_pdf_to_markdown(file_path: str) -> str:
    """
    Parses a PDF file and returns its content as a Markdown string, 
    preserving tables and reading order.
    """
    converter = DocumentConverter()
    result = converter.convert(file_path)
    return result.document.export_to_markdown()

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