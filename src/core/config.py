import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # Google Cloud Configuration
    PROJECT_ID: str = "decarbonaiv2" # Default/Placeholder, should be set via env var
    LOCATION: str = "us-central1"  # Changed from europe-west9 for better Gemini model availability
    BUCKET_NAME: str = "decarbonai-proofs"
    
    # App Config
    API_V1_STR: str = "/api"
    PROJECT_NAME: str = "DecarbonAI Backend"
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"

settings = Settings()
