"""
CV Parser Agent - Main agent for CV extraction and applicant data processing.
Handles:
- Scanning and processing all CVs from data/cvs folder
- Extracting structured data using Groq LLM
- Managing applicants.json with unique IDs
- Tracking processed CVs in cv_registry.json
- Preventing duplicate processing
"""
import json
import logging
import re
import asyncio
import hashlib
from pathlib import Path
from typing import Optional, Dict, List, Any
from datetime import datetime
from pydantic import BaseModel, Field
from openai import OpenAI

from src.config.settings import settings
from src.tools.document_processor import DocumentProcessor
from src.db.cv_registry import cv_registry

# Configure logger
logger = logging.getLogger(__name__)

class Experience(BaseModel):
    title: str
    company: str
    duration: Optional[str] = None
    description: Optional[str] = None

class Education(BaseModel):
    degree: str
    institution: str
    year: Optional[str] = None
    gpa: Optional[str] = None

class CVData(BaseModel):
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    skills: List[str] = Field(default_factory=list)
    experience: List[Experience] = Field(default_factory=list)
    education: List[Education] = Field(default_factory=list)
    summary: Optional[str] = None

class CVParserAgent:
    """
    Main CV Parser Agent - Orchestrates CV extraction workflow.
    Processes CVs and maintains applicants database.
    """
    
    def __init__(self, client: OpenAI = None):
        self.client = client or OpenAI(
            api_key=settings.groq_api_key,
            base_url="https://api.groq.com/openai/v1"
        )
        self.model = settings.groq_model
        self.document_processor = DocumentProcessor()
        self.applicant_data_file = Path("data/applicants.json")
        self.applicants_data: List[Dict] = []
        self.new_applicants_count = 0
        self.skipped_count = 0
        
        # Load existing applicant data
        self._load_applicant_data()
    
    def _load_applicant_data(self):
        """Load existing applicant data from JSON file"""
        if self.applicant_data_file.exists():
            try:
                with open(self.applicant_data_file, 'r') as f:
                    self.applicants_data = json.load(f)
                logger.info(f"Loaded {len(self.applicants_data)} existing applicants")
            except Exception as e:
                logger.error(f"Error loading applicant data: {e}")
                self.applicants_data = []
    
    def _save_applicant_data(self):
        """Save applicant data to JSON file"""
        try:
            with open(self.applicant_data_file, 'w') as f:
                json.dump(self.applicants_data, f, indent=2)
            logger.info(f"Saved {len(self.applicants_data)} total applicants")
        except Exception as e:
            logger.error(f"Error saving applicant data: {e}")
    
    def _get_next_applicant_id(self) -> int:
        """Get the next applicant ID"""
        if not self.applicants_data:
            return 1
        return max(app.get('applicant_id', 0) for app in self.applicants_data) + 1
    
    def _create_parsing_prompt(self, cv_text: str) -> str:
        """Create the prompt for CV parsing"""
        return f"""
You are an expert CV/Resume parser. Extract structured information from the following CV text and return it as a valid JSON object.

CV TEXT:
{cv_text[:3000]}

Extract the following information:
1. Full name (name)
2. Email address (email)
3. Phone number (phone)
4. List of skills (skills) - as an array
5. Work experience (experience) - as an array with title, company, duration, description
6. Education (education) - as an array with degree, institution, year, gpa
7. Professional summary (summary) - if available

Return ONLY a valid JSON object matching this structure:
{{
    "name": "string",
    "email": "string or null",
    "phone": "string or null",
    "skills": ["skill1", "skill2", ...],
    "experience": [
        {{
            "title": "Job Title",
            "company": "Company Name",
            "duration": "period",
            "description": "brief description"
        }}
    ],
    "education": [
        {{
            "degree": "Bachelor/Master/etc",
            "institution": "University Name",
            "year": "graduation year",
            "gpa": "GPA or null"
        }}
    ],
    "summary": "professional summary or null"
}}

IMPORTANT: Return ONLY the JSON object, no other text."""
    
    def _parse_cv_with_llm(self, cv_text: str) -> Dict[str, Any]:
        """Parse CV text using Groq LLM"""
        try:
            prompt = self._create_parsing_prompt(cv_text)
            
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=2000,
            )
            
            response_text = response.choices[0].message.content.strip()
            
            # Extract JSON
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                response_text = json_match.group()
            
            parsed_data = json.loads(response_text)
            logger.info(f"Successfully parsed CV for: {parsed_data.get('name', 'Unknown')}")
            return parsed_data
            
        except json.JSONDecodeError as e:
            logger.error(f"JSON parsing error: {e}")
            return {
                "name": "Unknown",
                "email": None,
                "phone": None,
                "skills": [],
                "experience": [],
                "education": [],
                "summary": None
            }
        except Exception as e:
            logger.error(f"Error parsing CV: {e}")
            return {
                "name": "Unknown",
                "email": None,
                "phone": None,
                "skills": [],
                "experience": [],
                "education": [],
                "summary": None
            }
    
    async def process_all_cvs_async(self) -> Dict:
        """
        Main agent workflow:
        1. Scan data/cvs folder
        2. Check registry (skip already processed)
        3. For NEW CVs: extract text, parse with LLM, store data
        4. Maintain applicants.json and cv_registry.json
        """
        cvs_dir = Path("data/cvs")
        
        if not cvs_dir.exists():
            logger.error(f"CVs directory not found: {cvs_dir}")
            return {"success": False, "error": "CVs directory not found"}
        
        # Find all CV files
        cv_files = list(cvs_dir.glob("*.pdf")) + list(cvs_dir.glob("*.docx")) + list(cvs_dir.glob("*.doc"))
        
        if not cv_files:
            logger.warning(f"No CV files found in {cvs_dir}")
            return {
                "success": True,
                "total_cvs": 0,
                "new_applicants": 0,
                "skipped": 0,
                "message": "No CV files found"
            }
        
        logger.info(f"Found {len(cv_files)} CV files - checking against registry...")
        self.new_applicants_count = 0
        self.skipped_count = 0
        
        for cv_path in cv_files:
            try:
                # Step 1: Process document to extract text
                doc_result = self.document_processor.process_document(cv_path)
                
                if doc_result.error:
                    logger.warning(f"Error processing {cv_path.name}: {doc_result.error}")
                    continue
                
                if not doc_result.content or not doc_result.content.strip():
                    logger.warning(f"No content extracted from {cv_path.name}")
                    continue
                
                # Step 2: Create hash
                content_hash = hashlib.md5(doc_result.content.encode('utf-8')).hexdigest()
                
                # Step 3: Check registry
                if cv_registry.is_processed(content_hash):
                    applicant_id = cv_registry.get_applicant_id(content_hash)
                    logger.info(f"⊘ SKIPPED (already processed): {cv_path.name} - Applicant ID #{applicant_id}")
                    self.skipped_count += 1
                    continue
                
                # Step 4: Parse new CV with LLM
                logger.info(f"🔄 PROCESSING NEW CV: {cv_path.name}")
                applicant_data = self._parse_cv_with_llm(doc_result.content)
                
                # Step 5: Assign ID and track
                applicant_id = self._get_next_applicant_id()
                applicant_data['applicant_id'] = applicant_id
                applicant_data['cv_filename'] = doc_result.filename
                applicant_data['cv_hash'] = content_hash
                applicant_data['processed_date'] = datetime.now().isoformat()
                applicant_data['file_type'] = doc_result.file_type
                
                # Step 6: Add to list
                self.applicants_data.append(applicant_data)
                logger.info(f"✓ NEW APPLICANT ADDED: #{applicant_id} - {applicant_data.get('name', 'Unknown')}")
                self.new_applicants_count += 1
                
                # Step 7: Register in registry
                cv_registry.register_cv(
                    content_hash,
                    applicant_id,
                    doc_result.filename,
                    doc_result.file_type
                )
                
            except Exception as e:
                logger.error(f"Error processing CV {cv_path.name}: {e}")
                continue
        
        # Save applicant data
        self._save_applicant_data()
        
        return {
            "success": True,
            "total_cvs": len(cv_files),
            "new_applicants": self.new_applicants_count,
            "skipped": self.skipped_count,
            "total_in_system": len(self.applicants_data),
            "message": f"Added {self.new_applicants_count} new applicant(s), skipped {self.skipped_count} already processed"
        }
    
    def process_all_cvs(self) -> Dict:
        """Synchronous wrapper"""
        try:
            return asyncio.run(self.process_all_cvs_async())
        except Exception as e:
            logger.error(f"Error in CV parser agent: {e}")
            return {"success": False, "error": str(e)}


# Global instance
cv_parser_agent = CVParserAgent()


def get_parser():
    """Get global parser instance"""
    return cv_parser_agent
