"""
Job Matcher Agent - Main agent for matching applicants to jobs.
Handles:
- Loading job descriptions from data/jobs folder
- Comparing applicant profiles against job requirements
- Intelligent skill matching (handles partial, similar, and overlapping skills)
- Ranking applicants by relevance for each job
- Storing matches in job_applicant_mappings.json
- Handling multi-job matches (applicants can be relevant for multiple jobs)
"""

import json
import logging
import re
from pathlib import Path
from typing import Optional, Dict, List, Any, Tuple
from datetime import datetime
from pydantic import BaseModel, Field
from openai import OpenAI

from src.config.settings import settings
from src.db.cv_registry import cv_registry
from src.db.knowledge_base import knowledge_base

# Configure logger
logger = logging.getLogger(__name__)

class JobRequirement(BaseModel):
    title: str
    description: str
    required_skills: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)
    required_experience_years: Optional[int] = None
    required_education: Optional[str] = None
    job_file: str = ""

class MatchScore(BaseModel):
    job_id: str
    job_title: str
    match_percentage: float  # 0-100
    matched_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    experience_match: float  # 0-100 (can be > 100 if overqualified)
    education_match: float  # 0-100
    skill_match_percentage: float  # matched_skills / total_required
    match_explanation: str = ""

class JobMatcherAgent:
    """
    Agent responsible for matching applicants to jobs intelligently.
    
    Matching Algorithm:
    1. Extract required/preferred skills from job description using Groq
    2. For each applicant:
       - Compare skills (exact, semantic, and partial matches)
       - Compare experience years
       - Compare education level
    3. Calculate match score:
       - Skill match: 50% weight (matched/required)
       - Experience match: 30% weight
       - Education match: 20% weight
    4. Rank all applicants for each job
    5. Store results mapping job_id -> ranked applicants
    
    Key Feature: Applicants can be relevant for multiple jobs
    """
    
    def __init__(self):
        self.groq_client = OpenAI(
            api_key=settings.groq_api_key,
            base_url="https://api.groq.com/openai/v1",
        )
        self.jobs: Dict[str, JobRequirement] = {}
        self.applicants_data: List[Dict[str, Any]] = []
        self.job_matches: Dict[str, List[Dict[str, Any]]] = {}
        self.match_results_file = Path("data/job_applicant_mappings.json")
        
    def load_jobs_from_folder(self) -> Dict[str, str]:
        """Load job descriptions from data/jobs folder"""
        jobs_folder = Path("data/jobs")
        jobs = {}
        
        if not jobs_folder.exists():
            logger.warning(f"Jobs folder not found: {jobs_folder}")
            return jobs
        
        for job_file in jobs_folder.glob("*.txt"):
            job_id = job_file.stem  # e.g., 'civil_engineer' from 'civil_engineer.txt'
            try:
                with open(job_file, "r", encoding="utf-8") as f:
                    content = f.read()
                jobs[job_id] = content
                logger.info(f"Loaded job: {job_id}")
            except Exception as e:
                logger.error(f"Error loading job file {job_file}: {e}")
        
        return jobs
    
    def extract_job_requirements(self, job_title: str, job_description: str) -> JobRequirement:
        """Use Groq LLM to extract structured requirements from job description"""
        prompt = f"""
You are a job description analyzer. Extract structured requirements from this job posting.
Return a JSON object with these fields:
{{
    "required_skills": ["skill1", "skill2", ...],
    "preferred_skills": ["skill1", "skill2", ...],
    "required_experience_years": number or null,
    "required_education": "degree type or null"
}}

Job Title: {job_title}

Job Description:
{job_description}

IMPORTANT: Return ONLY valid JSON, no other text.
"""
        
        try:
            response = self.groq_client.chat.completions.create(
                model=settings.groq_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=1000,
            )
            
            response_text = response.choices[0].message.content.strip()
            
            # Parse JSON response
            match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if match:
                json_str = match.group(0)
                job_req_dict = json.loads(json_str)
                
                return JobRequirement(
                    title=job_title,
                    description=job_description,
                    required_skills=job_req_dict.get("required_skills", []),
                    preferred_skills=job_req_dict.get("preferred_skills", []),
                    required_experience_years=job_req_dict.get("required_experience_years"),
                    required_education=job_req_dict.get("required_education"),
                    job_file=""
                )
            else:
                logger.error(f"Could not parse job requirements for {job_title}")
                return JobRequirement(title=job_title, description=job_description)
        
        except Exception as e:
            logger.error(f"Error extracting job requirements: {e}")
            return JobRequirement(title=job_title, description=job_description)
    
    def _normalize_skill(self, skill: str) -> str:
        """Normalize skill names for better matching"""
        return skill.lower().strip()
    
    def _calculate_skill_match(self, applicant_skills: List[str], 
                              required_skills: List[str],
                              preferred_skills: List[str]) -> Tuple[List[str], List[str], float]:
        """
        Calculate skill matches with semantic similarity.
        Returns: (matched_skills, missing_skills, match_percentage)
        """
        applicant_skills_norm = [self._normalize_skill(s) for s in applicant_skills]
        required_skills_norm = [self._normalize_skill(s) for s in required_skills]
        preferred_skills_norm = [self._normalize_skill(s) for s in preferred_skills]
        
        # Exact matches
        matched_required = [s for s in required_skills_norm if s in applicant_skills_norm]
        matched_preferred = [s for s in preferred_skills_norm if s in applicant_skills_norm]
        
        # Partial/semantic matches (e.g., "JavaScript" matches "JS", "C++" matches "C Plus Plus")
        matched_required_extended = list(set(matched_required))
        for req_skill in required_skills_norm:
            if req_skill not in matched_required:
                # Check for partial matches
                for app_skill in applicant_skills_norm:
                    if req_skill in app_skill or app_skill in req_skill:
                        matched_required_extended.append(req_skill)
                        break
                    # Check for common aliases
                    if self._are_skill_aliases(req_skill, app_skill):
                        matched_required_extended.append(req_skill)
                        break
        
        missing_required = [s for s in required_skills if self._normalize_skill(s) not in 
                           [self._normalize_skill(m) for m in matched_required_extended]]
        
        # Calculate percentage based on required skills
        if required_skills:
            match_percentage = (len(matched_required_extended) / len(required_skills)) * 100
        else:
            match_percentage = 100.0 if not required_skills else 0.0
        
        # Boost match if preferred skills are met
        if preferred_skills and matched_preferred:
            bonus = (len(matched_preferred) / len(preferred_skills)) * 10
            match_percentage = min(100, match_percentage + bonus)
        
        return matched_required_extended, missing_required, match_percentage
    
    def _are_skill_aliases(self, skill1: str, skill2: str) -> bool:
        """Check if two skills are aliases of each other"""
        aliases = {
            "python": ["py"],
            "javascript": ["js"],
            "typescript": ["ts"],
            "csharp": ["c#", "c sharp"],
            "cplusplus": ["c++", "cpp"],
            "golang": ["go"],
            "kubernetes": ["k8s"],
            "docker": ["containers"],
            "aws": ["amazon web services"],
            "gcp": ["google cloud"],
            "devops": ["dev ops", "infrastructure"],
            "machinelearning": ["ml", "machine learning"],
            "deeplearning": ["dl", "deep learning"],
        }
        
        skill1_norm = skill1.lower().replace(" ", "")
        skill2_norm = skill2.lower().replace(" ", "")
        
        for primary, alternates in aliases.items():
            if skill1_norm == primary and skill2_norm in [a.replace(" ", "") for a in alternates]:
                return True
            if skill2_norm == primary and skill1_norm in [a.replace(" ", "") for a in alternates]:
                return True
        
        return False
    
    def _calculate_experience_match(self, applicant_experience: List[Dict], 
                                   required_years: Optional[int]) -> float:
        """Calculate experience match percentage"""
        if not required_years:
            return 100.0
        
        # Count total experience years
        total_years = 0
        for exp in applicant_experience:
            duration_str = exp.get("duration", "")
            years = self._extract_years_from_duration(duration_str)
            total_years += years
        
        if total_years == 0:
            return 0.0
        
        # Calculate percentage (capped at 150% for overqualified)
        match_percentage = min(150, (total_years / required_years) * 100)
        return match_percentage
    
    def _extract_years_from_duration(self, duration_str: str) -> float:
        """Extract years from duration string like '2 years' or '2020-2023'"""
        if not duration_str:
            return 0
        
        duration_str = duration_str.lower()
        
        # Try to find explicit years mention
        match = re.search(r'(\d+)\s*(?:years?|yrs?)', duration_str)
        if match:
            return float(match.group(1))
        
        # Try to parse date range (2020-2023)
        matches = re.findall(r'\b(20\d{2})\b', duration_str)
        if len(matches) >= 2:
            try:
                return float(matches[-1]) - float(matches[0])
            except:
                pass
        
        # Default: assume 1 year if mentions a period
        if 'to' in duration_str or '-' in duration_str or 'present' in duration_str:
            return 1.0
        
        return 0
    
    def _calculate_education_match(self, applicant_education: List[Dict],
                                  required_education: Optional[str]) -> float:
        """Calculate education match percentage"""
        if not required_education:
            return 100.0
        
        if not applicant_education:
            return 0.0
        
        required_edu_norm = required_education.lower()
        
        # Define education hierarchy
        education_levels = {
            "phd": 5,
            "doctorate": 5,
            "masters": 4,
            "master's": 4,
            "mba": 4,
            "bachelors": 3,
            "bachelor's": 3,
            "associate": 2,
            "diploma": 2,
            "certificate": 1,
            "high school": 0,
            "highschool": 0,
        }
        
        required_level = 0
        for edu_type, level in education_levels.items():
            if edu_type in required_edu_norm:
                required_level = level
                break
        
        # Check applicant's highest education level
        max_applicant_level = 0
        for edu in applicant_education:
            degree = edu.get("degree") or ""  # Handle None values
            degree = degree.lower()
            for edu_type, level in education_levels.items():
                if edu_type in degree:
                    max_applicant_level = max(max_applicant_level, level)
                    break
        
        if max_applicant_level >= required_level:
            return 100.0
        elif max_applicant_level > 0:
            return (max_applicant_level / required_level) * 100
        else:
            return 0.0
    
    def calculate_match_score(self, applicant: Dict[str, Any], 
                             job_req: JobRequirement) -> MatchScore:
        """Calculate overall match score for an applicant against a job.
        
        Scoring: 90% LLM score + 10% feedback score (from knowledge base)
        """
        
        # Get applicant data
        applicant_skills = applicant.get("skills", [])
        applicant_experience = applicant.get("experience", [])
        applicant_education = applicant.get("education", [])
        applicant_name = applicant.get("name", "Unknown")
        
        # Calculate individual scores (LLM-based)
        matched_skills, missing_skills, skill_match = self._calculate_skill_match(
            applicant_skills,
            job_req.required_skills,
            job_req.preferred_skills
        )
        
        experience_match = self._calculate_experience_match(
            applicant_experience,
            job_req.required_experience_years
        )
        
        education_match = self._calculate_education_match(
            applicant_education,
            job_req.required_education
        )
        
        # Calculate LLM-based weighted score (90% weight)
        # 50% skill match, 30% experience, 20% education
        llm_score = (
            (skill_match * 0.5) +
            (min(experience_match, 100) * 0.3) +
            (education_match * 0.2)
        )
        
        # Get feedback score from knowledge base (10% weight)
        feedback_score = knowledge_base.get_feedback_score(job_req.title.lower().replace(" ", "_"), applicant_name)
        
        # Calculate final score: 90% LLM + 10% feedback
        if feedback_score is not None:
            overall_score = (llm_score * 0.9) + (feedback_score * 0.1)
            logger.info(f"Score for {applicant_name}: LLM={llm_score:.1f}%, Feedback={feedback_score:.1f}%, Final={overall_score:.1f}%")
        else:
            overall_score = llm_score
        
        # Generate explanation
        explanation = f"Skills: {skill_match:.0f}%, Experience: {experience_match:.0f}%, Education: {education_match:.0f}%"
        if feedback_score is not None:
            explanation += f" | Feedback: {feedback_score:.0f}%"
        
        return MatchScore(
            job_id=job_req.title.lower().replace(" ", "_"),
            job_title=job_req.title,
            match_percentage=overall_score,
            matched_skills=matched_skills,
            missing_skills=missing_skills,
            experience_match=experience_match,
            education_match=education_match,
            skill_match_percentage=skill_match,
            match_explanation=explanation
        )
    
    def match_applicants_to_jobs(self) -> Dict[str, Any]:
        """Main function: Match all applicants to all jobs - no duplicates per job"""
        
        logger.info("Starting Job Matcher Agent...")
        
        # Load jobs
        jobs_dict = self.load_jobs_from_folder()
        if not jobs_dict:
            return {
                "success": False,
                "error": "No job descriptions found in data/jobs folder",
                "total_jobs": 0,
                "total_applicants": 0,
            }
        
        # Load applicants
        applicants_file = Path("data/applicants.json")
        if not applicants_file.exists():
            return {
                "success": False,
                "error": "No applicants found. Run CV extraction first.",
                "total_jobs": len(jobs_dict),
                "total_applicants": 0,
            }
        
        with open(applicants_file, "r", encoding="utf-8") as f:
            applicants_raw = json.load(f)
        
        # Deduplicate applicants by name+email
        self.applicants_data = self._deduplicate_applicants(applicants_raw)
        
        logger.info(f"Loaded {len(applicants_raw)} total applicants, {len(self.applicants_data)} unique")
        logger.info(f"Loaded {len(jobs_dict)} jobs")
        
        # Extract job requirements using LLM
        job_requirements: Dict[str, JobRequirement] = {}
        for job_id, job_description in jobs_dict.items():
            logger.info(f"Extracting requirements for job: {job_id}")
            job_req = self.extract_job_requirements(job_id, job_description)
            job_req.job_file = job_id
            job_requirements[job_id] = job_req
        
        # Match applicants to each job
        self.job_matches = {}
        for job_id, job_req in job_requirements.items():
            matches = []
            
            for applicant in self.applicants_data:
                match_score = self.calculate_match_score(applicant, job_req)
                
                matches.append({
                    "applicant_id": applicant.get("applicant_id"),
                    "name": applicant.get("name"),
                    "email": applicant.get("email"),
                    "match_percentage": match_score.match_percentage,
                    "matched_skills": match_score.matched_skills,
                    "missing_skills": match_score.missing_skills,
                    "experience_match": match_score.experience_match,
                    "education_match": match_score.education_match,
                    "skill_match_percentage": match_score.skill_match_percentage,
                    "match_explanation": match_score.match_explanation,
                })
            
            # Sort by match percentage (highest first)
            matches.sort(key=lambda x: x["match_percentage"], reverse=True)
            
            # Add rank
            for idx, match in enumerate(matches, 1):
                match["rank"] = idx
            
            self.job_matches[job_id] = matches
            logger.info(f"Matched {len(matches)} unique applicants to job: {job_id}")
        
        # Save results
        self._save_matches()
        
        return {
            "success": True,
            "total_jobs": len(job_requirements),
            "total_applicants": len(self.applicants_data),
            "unique_matches": sum(len(matches) for matches in self.job_matches.values()),
            "message": f"Successfully matched {len(self.applicants_data)} unique applicants to {len(job_requirements)} jobs",
            "timestamp": datetime.now().isoformat(),
        }
    
    def _save_matches(self) -> None:
        """Save job-applicant matches to file"""
        output_data = {
            "timestamp": datetime.now().isoformat(),
            "job_applicant_mappings": self.job_matches,
            "summary": {
                "total_jobs": len(self.job_matches),
                "total_unique_applicants": len(self.applicants_data),
                "jobs_with_matches": sum(1 for job_matches in self.job_matches.values() if job_matches),
            }
        }
        
        with open(self.match_results_file, "w", encoding="utf-8") as f:
            json.dump(output_data, f, indent=2)
        
        logger.info(f"Saved job-applicant matches to {self.match_results_file}")

    def _deduplicate_applicants(self, applicants: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Remove duplicate applicants by name+email combination"""
        seen = set()
        unique_applicants = []
        
        for applicant in applicants:
            name = (applicant.get("name") or "").lower().strip() if applicant.get("name") else ""
            email = (applicant.get("email") or "").lower().strip()
            
            key = (name, email)
            if key not in seen:
                seen.add(key)
                unique_applicants.append(applicant)
        
        logger.info(f"Deduplicated: {len(applicants)} → {len(unique_applicants)} unique applicants")
        return unique_applicants

# Global instance for orchestrator to use
job_matcher_agent = JobMatcherAgent()

