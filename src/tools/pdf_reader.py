"""
PDF Reading tool using PyMuPDF with RapidOCR fallback.
Optimized for performance using direct memory transfer.
"""
from pathlib import Path
import fitz  # type: ignore
from rapidocr_onnxruntime import RapidOCR
import numpy as np
from src.utils.text_utils import clean_text

# Initialize RapidOCR
ocr_engine = RapidOCR()

def read_pdf(file_path: Path) -> str:
    """
    Extract text from a PDF file efficiently.
    Uses PyMuPDF for text layers and RapidOCR for images.
    
    Args:
        file_path: Path to the PDF file
        
    Returns:
        Extracted and cleaned text content
    """
    if not file_path.exists():
        raise ValueError(f"File not found: {file_path}")
        
    if file_path.suffix.lower() != ".pdf":
        raise ValueError(f"Not a PDF file: {file_path}")
        
    text_content = []
    
    try:
        with fitz.open(file_path) as doc:
            for page in doc:
                text = page.get_text()
                
                # Heuristic: if text is too short, page might be an image
                if len(text.strip()) > 50:
                    text_content.append(text)
                else:
                    # Fallback to OCR
                    ocr_text = _ocr_page(page)
                    
                    # Use OCR text if it provided more content
                    if len(ocr_text) > len(text.strip()):
                        text_content.append(ocr_text)
                    else:
                        text_content.append(text)
                
        full_text = "\n".join(text_content)
        return clean_text(full_text)
        
    except Exception as e:
        # Pass through specific errors, wrap others
        if isinstance(e, ValueError):
            raise
        raise Exception(f"Failed to read PDF {file_path.name}: {e}")

def _ocr_page(page) -> str:
    """
    Perform OCR on a PDF page using RapidOCR with numpy buffer.
    """
    try:
        # Get image from page (high DPI for accuracy)
        # alpha=False ensures RGB (3 channels) instead of RGBA (4)
        pix = page.get_pixmap(dpi=300, alpha=False)
        
        # Convert raw samples to numpy array directly (Zero-Copy-ish)
        # pix.samples is a bytes object of the pixels
        img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)
        
        # RapidOCR accepts numpy array
        result, _ = ocr_engine(img_array)
        
        if result:
            # Result is list of [box, text, score]
            text_parts = [line[1] for line in result if line[1].strip()]
            return "\n".join(text_parts)
            
        return ""
        
    except Exception as e:
        return f"[OCR Failed: {e}]"
