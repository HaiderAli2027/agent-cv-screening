"""
Text processing utility functions for the resume screening agent.
"""
import re
import unicodedata
from typing import Optional

def clean_text(text: str) -> str:
    """
    Clean and normalize text extracted from documents.
    
    Args:
        text: Raw text string
        
    Returns:
        Cleaned text string
    """
    if not text:
        return ""
        
    # Unicode normalization (NFKC ensures compatibility)
    text = unicodedata.normalize("NFKC", text)
    
    # Remove null bytes and non-printable characters
    text = text.replace("\x00", "")
    
    # Replace multiple whitespaces/newlines with single space/newline
    # Using regex to handle various whitespace characters
    text = re.sub(r'\s+', ' ', text).strip()
    
    return text

def extract_email(text: str) -> Optional[str]:
    """
    Extract the first email address found in the text.
    
    Args:
        text: Input text
        
    Returns:
        Email string if found, else None
    """
    # Robust email regex
    email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
    match = re.search(email_pattern, text)
    return match.group(0) if match else None

def extract_phone(text: str) -> Optional[str]:
    """
    Extract the first phone number found in the text.
    Note: This is a heuristics-based approach and may not catch all formats.
    
    Args:
        text: Input text
        
    Returns:
        Phone number string if found, else None
    """
    # Matches common phone formats:
    # +1-555-555-5555, (555) 555-5555, 555.555.5555, etc.
    phone_pattern = r'(\+\d{1,3}[-.]?)?\(?\d{3}\)?[-.]?\d{3}[-.]?\d{4}'
    match = re.search(phone_pattern, text)
    return match.group(0) if match else None
