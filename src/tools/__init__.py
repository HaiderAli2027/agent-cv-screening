"""
Document reading and processing tools.
"""
from src.tools.pdf_reader import read_pdf
from src.tools.docx_reader import read_docx
from src.tools.document_processor import document_processor, DocumentProcessor, DocumentResult

__all__ = ["read_pdf", "read_docx", "document_processor", "DocumentProcessor", "DocumentResult"]
