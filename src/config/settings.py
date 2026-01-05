"""
Configuration management for Resume Screening Agent (Groq + Simple LLM Matching)
"""
from pathlib import Path
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Project root directory (computed once)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""
    
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # --- Groq Configuration ---
    groq_api_key: str = Field(
        default="",
        description="Groq API key for accessing llama3"
    )
    groq_model: str = Field(
        default="llama-3.1-8b-instant",
        description="Groq model name (llama-3.1-8b-instant, llama-3.1-70b-versatile, etc.)"
    )
    
    # --- Application Limits ---
    # Relaxed limits for local inference
    max_requests_per_minute: int = Field(default=60)
    
    # --- Project Paths ---
    cv_directory: str = Field(default="data/cvs")
    
    # --- Processing ---
    max_file_size_mb: int = Field(default=10)
    enable_pii_detection: bool = Field(default=True)
    
    # --- File Types ---
    allowed_file_types: str = Field(
        default="pdf,docx,doc",
        description="Comma-separated list of allowed file extensions"
    )

    @property
    def file_types(self) -> List[str]:
        """Get allowed file types as a list"""
        return [ext.strip().lower().replace(".", "") for ext in self.allowed_file_types.split(",")]
        
    @property
    def cv_path(self) -> Path:
        """Resolve CV directory absolute path"""
        path = Path(self.cv_directory)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        path.mkdir(parents=True, exist_ok=True)
        return path
        
    @property
    def db_path(self) -> Path:
        """Resolve ChromaDB path"""
        path = Path(self.chroma_db_path)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        path.mkdir(parents=True, exist_ok=True)
        return path

# Global settings instance
settings = Settings()