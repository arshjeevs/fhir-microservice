import os
import json
import pandas as pd

OUTPUT_DIR = "NHA384_Output" 
os.makedirs(OUTPUT_DIR, exist_ok=True)

def save_fhir_json(fhir_bundle: dict, original_filename: str) -> str:
    """Saves the FHIR bundle as a JSON file in the output directory."""
    
    # Ensure output directory exists
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # Clean naming and standard string concatenation to avoid complex formatting
    base_name = os.path.splitext(original_filename)[0]
    safe_filename = base_name.replace(" ", "_")
    output_filename = safe_filename + "_fhir_bundle.json"
    
    output_path = os.path.join(OUTPUT_DIR, output_filename)
    
    with open(output_path, "w", encoding="utf-8") as file_out:
        json.dump(fhir_bundle, file_out, indent=4)
        
    return output_path

def generate_mapping_excel(extracted_data: dict, fhir_bundle: dict, original_filename: str) -> str:
    """Generates the required FHIR Mapping Excel file for the hackathon jury."""
    mapping_rows = list()
    
    # Helper function to keep the logic clean and eliminate repeating curly braces
    def add_mapping_row(source_field, extracted_val, fhir_res, fhir_path):
        row_data = dict()
        row_data["Source Field"] = source_field
        row_data["Extracted Value"] = extracted_val
        row_data["FHIR Resource"] = fhir_res
        row_data["FHIR Path"] = fhir_path
        mapping_rows.append(row_data)

    # 1. Map Patient Data
    patient_name = extracted_data.get("patient_name")
    if patient_name:
        add_mapping_row("Patient Name", patient_name, "Patient", "Patient.name.text")

    patient_id = extracted_data.get("patient_id")
    if patient_id:
        add_mapping_row("Patient ID", patient_id, "Patient", "Patient.identifier.value")

    patient_gender = extracted_data.get("patient_gender")
    if patient_gender:
        add_mapping_row("Patient Gender", patient_gender, "Patient", "Patient.gender")

    patient_age = extracted_data.get("patient_age")
    if patient_age:
        add_mapping_row("Patient Age", patient_age, "Patient", "Patient.extension:patient-age.valueString")

    patient_dob = extracted_data.get("patient_dob")
    if patient_dob:
        add_mapping_row("Patient DOB", patient_dob, "Patient", "Patient.birthDate")

    provider_name = extracted_data.get("provider_name")
    if provider_name:
        add_mapping_row("Provider Name", provider_name, "Composition/Claim", "Composition.author.display & Claim.provider.display")

    hospital_name = extracted_data.get("hospital_name")
    if hospital_name:
        add_mapping_row("Hospital Name", hospital_name, "Organization", "Organization.name")

    admission_date = extracted_data.get("admission_date")
    if admission_date:
        add_mapping_row("Admission Date", admission_date, "Composition", "Composition.event.period.start")

    discharge_date = extracted_data.get("discharge_date")
    if discharge_date:
        add_mapping_row("Discharge Date", discharge_date, "Composition", "Composition.event.period.end")
        
    # 2. Map Chief Complaints
    complaints = extracted_data.get("chief_complaints", list())
    for complaint in complaints:
        condition_name = complaint.get("condition_name")
        add_mapping_row("Chief Complaint", condition_name, "Condition", "Condition.code.text & Composition.section:ChiefComplaints")
        
    # 3. Map Lab Results
    lab_results = extracted_data.get("lab_results", list())
    for obs in lab_results:
        test_name = obs.get("test_name", "")
        test_value = str(obs.get("value", ""))
        test_unit = obs.get("unit", "")
        
        # Clean string addition instead of complex inline formatting
        combined_result = test_name + " - " + test_value + " " + test_unit
        
        add_mapping_row("Investigation / Lab Test", combined_result.strip(), "Observation", "Observation.code.text & Observation.valueString")

    # Create DataFrame and save to Excel
    df = pd.DataFrame(mapping_rows)
    
    # Ensure output directory exists
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    base_name = os.path.splitext(original_filename)[0]
    safe_filename = base_name.replace(" ", "_")
    excel_filename = safe_filename + "_mapping_sheet.xlsx"
    
    excel_path = os.path.join(OUTPUT_DIR, excel_filename)
    df.to_excel(excel_path, index=False)
    
    return excel_path