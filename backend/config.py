"""
Application configuration using Pydantic Settings.
"""
from functools import lru_cache
from pathlib import Path
from typing import Optional
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Get the directory where this config file is located
CONFIG_DIR = Path(__file__).parent
ENV_FILE = CONFIG_DIR / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # LLM API Keys
    MAYNOR_API_KEY: Optional[str] = None  # Primary: MaynorAPI (OpenAI-compatible proxy)
    MAYNOR_BASE_URL: str = "https://apipro.maynor1024.live"  # MaynorAPI base URL
    GOOGLE_API_KEY: Optional[str] = None  # Fallback (new name as of 2025-05)
    GEMINI_API_KEY: Optional[str] = None  # Fallback (deprecated)
    BROWSER_USE_API_KEY: Optional[str] = None  # Optional: For ChatBrowserUse if needed

    # Supabase Configuration
    SUPABASE_URL: str
    SUPABASE_ANON_KEY: str
    SUPABASE_SECRET_KEY: str
    SUPABASE_PUBLISHABLE_KEY: str

    # Security - MUST be set in .env, no default for security reasons
    API_KEY_ENCRYPTION_SECRET: str

    @field_validator('API_KEY_ENCRYPTION_SECRET')
    @classmethod
    def validate_encryption_secret(cls, v: str) -> str:
        """Validate encryption secret is secure."""
        if not v:
            raise ValueError(
                "API_KEY_ENCRYPTION_SECRET must be set in .env file. "
                "Generate with: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
            )
        if len(v) < 32:
            raise ValueError(
                f"API_KEY_ENCRYPTION_SECRET too short ({len(v)} chars). "
                f"Must be at least 32 characters for security."
            )
        # Prevent use of example/default secrets
        insecure_patterns = [
            "default",
            "change-me",
            "example",
            "test-secret",
            "your-secret-here"
        ]
        v_lower = v.lower()
        for pattern in insecure_patterns:
            if pattern in v_lower:
                raise ValueError(
                    f"API_KEY_ENCRYPTION_SECRET appears to be a placeholder/default value. "
                    f"Use a cryptographically secure random key."
                )
        return v

    # Browser Configuration
    HEADLESS: bool = True
    DEBUG: bool = False

    # Logging Configuration
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    # LLM Model Configuration (via MaynorAPI - OpenAI compatible)
    DEFAULT_LLM_MODEL: str = "gpt-5.2"
    ROOT_CAUSE_ANALYSIS_MODEL: str = "gpt-5.2"
    VISION_MODEL: str = "gpt-4.1-nano"            # Phase 4: Screenshot analysis
    EMBEDDING_MODEL: str = "text-embedding-3-large"  # Embedding memory & knowledge base
    MEMORY_SCORING_MODEL: str = "gpt-4.1-nano"    # Batch importance scoring (cheap)
    PLANNING_MODEL: str = "gpt-4.1-mini"          # Phase 5: Strategic planning

    # Persona Engine feature flags (Phase 1-3)
    ENABLE_PAGE_CONTEXT: bool = True     # Phase 1: DOM extraction
    ENABLE_STATE_MANAGER: bool = True    # Phase 2: Metric blending + emotional state
    ENABLE_REFLECTION: bool = True       # Phase 3: Self-correction loop
    ENABLE_VISION_ANALYSIS: bool = True  # Phase 4: Screenshot analysis via Gemini Flash
    ENABLE_PLANNING: bool = True          # Phase 5: Strategic planning agent
    ENABLE_NAVIGATION_CONTROL: bool = False  # Phase 6: Intermittent LLM guidance (experimental)

    @field_validator('LOG_LEVEL')
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """Validate log level is valid."""
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        v_upper = v.upper()
        if v_upper not in valid_levels:
            raise ValueError(f"LOG_LEVEL must be one of {valid_levels}")
        return v_upper

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

    def get_maynor_api_key(self) -> Optional[str]:
        """Get MaynorAPI key."""
        return self.MAYNOR_API_KEY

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
