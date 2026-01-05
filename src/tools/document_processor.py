"""
Unified Document Processor for Resume Screening
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, List, Dict, Any, Set
import logging
import hashlib
import shutil

from src.config.settings import settings
from src.tools.pdf_reader import read_pdf
from src.tools.docx_reader import read_docx
from src.utils.text_utils import extract_email, extract_phone

# Configure logger
logger = logging.getLogger(__name__)

@dataclass
class DocumentResult:
    """Structured result from document processing"""
    content: str
    metadata: Dict[str, Any]
    filename: str
    file_type: str
    email: Optional[str] = None
    phone: Optional[str] = None
    error: Optional[str] = None
    original_filename: Optional[str] = None

class DocumentProcessor:
    """
    Handles reading, validating, deduplicating, and renaming documents.
    """
    
    def __init__(self):
        self.allowed_extensions = settings.file_types
        self.max_size_mb = settings.max_file_size_mb
        self._processed_hashes: Set[str] = set()
        self._next_id = 1
        
    def reset_counter(self):
        """Reset the renaming counter (useful for batch runs)"""
        self._next_id = 1
        self._processed_hashes.clear()
        
    def process_document(self, file_path: Path) -> DocumentResult:
        """
        Process a single document:
        1. Read content
        2. Deduplicate (delete if duplicate content)
        3. Rename to applicant_{id}.ext
        4. Extract metadata
        """
        try:
            # 1. Validate file exists and size
            self._validate_file(file_path)
            
            original_name = file_path.name
            ext = file_path.suffix.lower().replace(".", "")
            
            # 2. Extract Content
            content = ""
            if ext == "pdf":
                content = read_pdf(file_path)
            elif ext in ["docx", "doc"]:
                content = read_docx(file_path)
            else:
                raise ValueError(f"Unsupported file type: {ext}")
            
            if not content.strip():
                raise ValueError("Extracted content is empty")

            # 3. Deduplication Check
            content_hash = hashlib.md5(content.encode('utf-8')).hexdigest()
            if content_hash in self._processed_hashes:
                # Duplicate found - DELETE file
                file_path.unlink()
                return DocumentResult(
                    content="",
                    metadata={},
                    filename=file_path.name,
                    file_type=ext,
                    error=f"Duplicate content - file deleted (Original: {original_name})"
                )
            
            self._processed_hashes.add(content_hash)

            # 4. Rename File
            # Skip renaming if already matches pattern to avoid confusion? 
            # User asked to "rename... so it will be cleared" -> Renaming everything guarantees sequence.
            new_filename = f"applicant_{self._next_id}.{ext}"
            new_path = file_path.parent / new_filename
            
            # Ensure we don't overwrite an existing file that hasn't been processed yet
            # Simple conflict resolution: if target exists and isn't self, increment ID
            while new_path.exists() and new_path != file_path:
                # If the conflicting file is NOT one we just renamed, we have a name collision.
                # But since we're iterating through the dir, this might get complex.
                # EASIER STRATEGY: Rename to temporary, then final? 
                # Or just assume linear processing. 
                # Let's increment ID until free.
                self._next_id += 1
                new_filename = f"applicant_{self._next_id}.{ext}"
                new_path = file_path.parent / new_filename
            
            file_path.rename(new_path)
            self._next_id += 1
            
            processed_path = new_path

            # 5. Extract Entities
            email = None
            phone = None
            if settings.enable_pii_detection:
                email = extract_email(content)
                phone = extract_phone(content)
                
            return DocumentResult(
                content=content,
                metadata={
                    "size_bytes": processed_path.stat().st_size,
                    "path": str(processed_path),
                    "hash": content_hash
                },
                filename=processed_path.name,
                file_type=ext,
                email=email,
                phone=phone,
                original_filename=original_name
            )
            
        except Exception as e:
            logger.error(f"Error processing {file_path.name}: {e}")
            return DocumentResult(
                content="",
                metadata={},
                filename=file_path.name,
                file_type=file_path.suffix.replace(".", ""),
                error=str(e),
                original_filename=file_path.name
            )

    def _validate_file(self, file_path: Path):
        """Pre-check file validity"""
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
            
        # Check size
        size_mb = file_path.stat().st_size / (1024 * 1024)
        if size_mb > self.max_size_mb:
            raise ValueError(f"File too large: {size_mb:.2f}MB (Max {self.max_size_mb}MB)")
            
        # Check extension
        ext = file_path.suffix.lower().replace(".", "")
        if ext not in self.allowed_extensions:
            raise ValueError(f"File type '{ext}' not allowed. Allowed: {self.allowed_extensions}")

# Global instance
document_processor = DocumentProcessor()
