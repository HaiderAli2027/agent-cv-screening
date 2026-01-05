"""
DOCX/DOC Reading tool using python-docx
"""
from pathlib import Path
from typing import List
import docx  # type: ignore
from src.utils.text_utils import clean_text

def read_docx(file_path: Path) -> str:
    """
    Extract text from a DOCX file using python-docx.
    Reads paragraphs and tables.
    
    Args:
        file_path: Path to the DOCX file
        
    Returns:
        Extracted and cleaned text content
        
    Raises:
        ValueError: If file is not a DOCX
        Exception: If processing fails
    """
    if not file_path.exists():
        raise ValueError(f"File not found: {file_path}")
        
    if file_path.suffix.lower() not in [".docx", ".doc"]:
        raise ValueError(f"Not a Word document: {file_path}")
        
    try:
        # TODO: Add specific support for legacy .doc files if needed
        # For now, we assume .doc files might be readable or need conversion
        if file_path.suffix.lower() == ".doc":
             # Placeholder: .doc handling usually requires tools like antiword or comtypes on Windows
             raise NotImplementedError("Legacy .doc files not yet supported directly. Please convert to .docx or .pdf")

        doc = docx.Document(file_path)
        text_content: List[str] = []
        
        # Extract paragraphs
        for para in doc.paragraphs:
            if para.text.strip():
                text_content.append(para.text)
                
        # Extract tables
        for table in doc.tables:
            for row in table.rows:
                row_text = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_text:
                    text_content.append(" | ".join(row_text))
                    
        full_text = "\n".join(text_content)
        return clean_text(full_text)
        
    except Exception as e:
        raise Exception(f"Failed to read DOCX {file_path.name}: {str(e)}")
