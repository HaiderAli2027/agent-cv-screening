"""
CV Processing Registry - Track processed CVs to avoid duplicate LLM calls.
Uses a metadata file to record which CVs have been processed.
"""
import json
import logging
from pathlib import Path
from typing import Dict, Set, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

class CVRegistry:
    """
    Manages CV processing history to prevent re-processing.
    Tracks CV hashes and applicant IDs for efficient lookup.
    """
    
    def __init__(self, registry_file: Path = Path("data/cv_registry.json")):
        self.registry_file = registry_file
        self.registry: Dict = {}
        self._load_registry()
    
    def _load_registry(self) -> None:
        """Load registry from file"""
        if self.registry_file.exists():
            try:
                with open(self.registry_file, 'r') as f:
                    self.registry = json.load(f)
                logger.info(f"Loaded registry with {len(self.registry.get('processed', {}))} processed CVs")
            except Exception as e:
                logger.error(f"Error loading registry: {e}")
                self.registry = {"processed": {}, "metadata": {}}
        else:
            self.registry = {"processed": {}, "metadata": {}}
    
    def _save_registry(self) -> None:
        """Save registry to file"""
        try:
            self.registry_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.registry_file, 'w') as f:
                json.dump(self.registry, f, indent=2)
            logger.debug(f"Saved registry with {len(self.registry.get('processed', {}))} processed CVs")
        except Exception as e:
            logger.error(f"Error saving registry: {e}")
    
    def is_processed(self, cv_hash: str) -> bool:
        """Check if a CV with this hash has already been processed"""
        return cv_hash in self.registry.get("processed", {})
    
    def get_applicant_id(self, cv_hash: str) -> Optional[int]:
        """Get the applicant ID for a processed CV"""
        processed = self.registry.get("processed", {})
        return processed.get(cv_hash, {}).get("applicant_id")
    
    def register_cv(self, cv_hash: str, applicant_id: int, filename: str, 
                    file_type: str) -> None:
        """Register a newly processed CV"""
        if "processed" not in self.registry:
            self.registry["processed"] = {}
        
        self.registry["processed"][cv_hash] = {
            "applicant_id": applicant_id,
            "filename": filename,
            "file_type": file_type,
            "processed_date": datetime.now().isoformat(),
            "cv_hash": cv_hash
        }
        self._save_registry()
        logger.info(f"Registered CV: {filename} (Applicant ID: {applicant_id})")
    
    def get_all_processed_hashes(self) -> Set[str]:
        """Get all processed CV hashes"""
        return set(self.registry.get("processed", {}).keys())
    
    def get_processed_count(self) -> int:
        """Get count of processed CVs"""
        return len(self.registry.get("processed", {}))
    
    def clear_registry(self) -> None:
        """Clear the entire registry (use with caution)"""
        self.registry = {"processed": {}, "metadata": {}}
        self._save_registry()
        logger.warning("Registry cleared!")


# Global registry instance
cv_registry = CVRegistry()
