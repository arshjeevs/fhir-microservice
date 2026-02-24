import os
import json
from dotenv import load_dotenv
from groq import Groq
from schemas import ClinicalExtraction

# Load environment variables from the.env file
load_dotenv()

# Initialize the Groq client
client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

def extract_clinical_entities(markdown_text: str, doc_type: str) -> dict:
    """
    Passes the parsed document to the LLM to extract structured entities 
    based on our Pydantic schema.
    """
    prompt = f"""
    You are an expert clinical data extractor. Your job is to read the following medical document 
    and extract the data strictly adhering to the requested JSON schema.
    
    Document Type: {doc_type}
    
    Document Text:
    {markdown_text}
    
    Extract the data and return ONLY a valid JSON object matching this exact schema:
    {ClinicalExtraction.model_json_schema()}
    """

    response = client.chat.completions.create(
        messages=[{"role": "user", "content": prompt}],
        model="llama-3.3-70b-versatile",
        temperature=0.0, # Keeps extraction deterministic and factual
        response_format={"type": "json_object"} # Forces strictly valid JSON
    )
    
    # Parse the JSON string returned by the LLM into a Python dictionary
    print(f"LLM Response: {response.choices[0].message.content}")  # Debugging output
    extracted_json = json.loads(response.choices[0].message.content)
    return extracted_json