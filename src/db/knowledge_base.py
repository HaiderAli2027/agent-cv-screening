"""
Knowledge Base Module - Stores and retrieves human feedback for applicants.
Used by JobMatcher to adjust selection scores based on feedback (10% weight).
"""
import json
import logging
from pathlib import Path
from typing import Optional, Dict, List, Any
from datetime import datetime

logger = logging.getLogger(__name__)

class KnowledgeBase:
    """Manages feedback knowledge base for applicants."""
    
    def __init__(self, db_path: str = "data/knowledge_base.json"):
        """Initialize knowledge base with JSON storage."""
        self.db_path = Path(db_path)
        self._ensure_db_exists()
    
    def _ensure_db_exists(self) -> None:
        """Create knowledge base file if it doesn't exist."""
        if not self.db_path.exists():
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._save_data({
                "feedback": [],
                "applicant_profiles": {},
                "last_updated": datetime.now().isoformat()
            })
            logger.info(f"Created knowledge base at {self.db_path}")
    
    def _load_data(self) -> Dict[str, Any]:
        """Load knowledge base data."""
        try:
            with open(self.db_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading knowledge base: {e}")
            return {"feedback": [], "applicant_profiles": {}, "last_updated": datetime.now().isoformat()}
    
    def _save_data(self, data: Dict[str, Any]) -> None:
        """Save knowledge base data."""
        try:
            with open(self.db_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            logger.info("Knowledge base saved successfully")
        except Exception as e:
            logger.error(f"Error saving knowledge base: {e}")
    
    def save_feedback(self, job_id: str, applicant_name: str, 
                     feedback_score: float, comment: str = "") -> bool:
        """
        Save feedback for an applicant.
        
        Args:
            job_id: Job identifier
            applicant_name: Applicant name
            feedback_score: Score from 0-100 (0=reject, 100=perfect)
            comment: Optional feedback comment
        
        Returns:
            True if saved successfully
        """
        try:
            data = self._load_data()
            
            # Clamp score between 0-100
            score = max(0, min(100, feedback_score))
            
            feedback_entry = {
                "job_id": job_id,
                "applicant_name": applicant_name,
                "score": score,
                "comment": comment,
                "timestamp": datetime.now().isoformat()
            }
            
            data["feedback"].append(feedback_entry)
            data["last_updated"] = datetime.now().isoformat()
            
            self._save_data(data)
            logger.info(f"Feedback saved for {applicant_name} on {job_id}: score={score}")
            return True
        except Exception as e:
            logger.error(f"Error saving feedback: {e}")
            return False
    
    def get_feedback_score(self, job_id: str, applicant_name: str) -> Optional[float]:
        """
        Get feedback score for an applicant.
        
        Args:
            job_id: Job identifier
            applicant_name: Applicant name
        
        Returns:
            Feedback score (0-100) or None if no feedback
        """
        try:
            data = self._load_data()
            
            for feedback in reversed(data.get("feedback", [])):
                if feedback["job_id"] == job_id and feedback["applicant_name"].lower() == applicant_name.lower():
                    return feedback["score"]
            
            return None
        except Exception as e:
            logger.error(f"Error getting feedback: {e}")
            return None
    
    def get_feedback_history(self, applicant_name: str) -> List[Dict[str, Any]]:
        """
        Get all feedback history for an applicant.
        
        Args:
            applicant_name: Applicant name
        
        Returns:
            List of feedback entries
        """
        try:
            data = self._load_data()
            
            history = [
                f for f in data.get("feedback", [])
                if f["applicant_name"].lower() == applicant_name.lower()
            ]
            
            return sorted(history, key=lambda x: x["timestamp"], reverse=True)
        except Exception as e:
            logger.error(f"Error getting feedback history: {e}")
            return []
    
    def get_average_feedback(self, applicant_name: str) -> Optional[float]:
        """
        Get average feedback score for an applicant across all jobs.
        
        Args:
            applicant_name: Applicant name
        
        Returns:
            Average feedback score or None
        """
        try:
            history = self.get_feedback_history(applicant_name)
            
            if not history:
                return None
            
            avg_score = sum(f["score"] for f in history) / len(history)
            return round(avg_score, 2)
        except Exception as e:
            logger.error(f"Error calculating average feedback: {e}")
            return None
    
    def get_job_feedback_summary(self, job_id: str) -> Dict[str, Any]:
        """
        Get feedback summary for a job.
        
        Args:
            job_id: Job identifier
        
        Returns:
            Summary of feedback for the job
        """
        try:
            data = self._load_data()
            
            job_feedback = [
                f for f in data.get("feedback", [])
                if f["job_id"] == job_id
            ]
            
            if not job_feedback:
                return {"total_feedback": 0, "applicants": []}
            
            return {
                "total_feedback": len(job_feedback),
                "average_score": round(sum(f["score"] for f in job_feedback) / len(job_feedback), 2),
                "applicants": len(set(f["applicant_name"] for f in job_feedback)),
                "recent": job_feedback[-5:]  # Last 5 feedback entries
            }
        except Exception as e:
            logger.error(f"Error getting job feedback summary: {e}")
            return {"total_feedback": 0}
    
    def clear_feedback(self) -> bool:
        """Clear all feedback data (for testing/reset)."""
        try:
            self._save_data({
                "feedback": [],
                "applicant_profiles": {},
                "last_updated": datetime.now().isoformat()
            })
            logger.info("Knowledge base cleared")
            return True
        except Exception as e:
            logger.error(f"Error clearing knowledge base: {e}")
            return False


# Global instance for use across agents
knowledge_base = KnowledgeBase()
