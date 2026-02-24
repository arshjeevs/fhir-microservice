from fastapi import FastAPI, UploadFile, File, HTTPException
from pydantic import BaseModel
import os
import shutil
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

class ConversionResponse(BaseModel):
    filename: str
    document_type: str
    json_output_path: str
    excel_mapping_path: str

@app.post("/api/v1/convert", response_model=ConversionResponse)
async def process_document(file: UploadFile = File(...)):
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
        
    temp_filepath = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}_{file.filename}")
    
    try:
        with open(temp_filepath, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        # Stage 1: Parse Layout & Classify
        markdown_content = parse_pdf_to_markdown(temp_filepath)
        doc_type = classify_document(markdown_content)
        
        # Stage 2: Extract Entities via LLM
        extracted_entities = extract_clinical_entities(markdown_content, doc_type)
        
        # Stage 3: Map to FHIR Bundle
        fhir_payload = map_to_fhir_bundle(extracted_entities, doc_type)
        
        # Stage 4: Generate Output Files for Hackathon Submission
        json_path = save_fhir_json(fhir_payload, file.filename)
        excel_path = generate_mapping_excel(extracted_entities, fhir_payload, file.filename)
        
        return ConversionResponse(
            filename=file.filename,
            document_type=doc_type,
            json_output_path=json_path,
            excel_mapping_path=excel_path
        )
        
    except Exception as e:
        print(traceback.format_exc())  # Log the full stack trace for debugging
        print(f"Error processing document: {str(e)}")  # Log the error for debugging
        raise HTTPException(status_code=500, detail=f"Error processing document: {str(e)}")
        
    finally:
        if os.path.exists(temp_filepath):
            os.remove(temp_filepath)