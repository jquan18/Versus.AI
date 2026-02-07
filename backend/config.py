"""
Application configuration using Pydantic Settings.
"""
from functools import lru_cache
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # LLM API Keys (always use own models)
    GOOGLE_API_KEY: Optional[str] = None  # Preferred (new name as of 2025-05)
    GEMINI_API_KEY: Optional[str] = None  # Backward compat (deprecated)
    BROWSER_USE_API_KEY: Optional[str] = None  # Optional: For ChatBrowserUse if needed

    # Supabase Configuration
    SUPABASE_URL: str
    SUPABASE_ANON_KEY: str
    SUPABASE_SECRET_KEY: str
    SUPABASE_PUBLISHABLE_KEY: str

    # Security
    API_KEY_ENCRYPTION_SECRET: str = "default-32-char-secret-change-me!"

    # Browser Configuration
    HEADLESS: bool = True
    DEBUG: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

    def get_google_api_key(self) -> Optional[str]:
        """Get Google API key (tries GOOGLE_API_KEY first, then GEMINI_API_KEY)."""
        return self.GOOGLE_API_KEY or self.GEMINI_API_KEY


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached application settings.

    Returns:
        Settings: Application settings instance
    """
    return Settings()
