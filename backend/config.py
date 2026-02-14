"""
Application configuration using Pydantic Settings.
"""
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Get the directory where this config file is located
CONFIG_DIR = Path(__file__).parent
ENV_FILE = CONFIG_DIR / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # LLM API Keys
    OPENAI_API_KEY: Optional[str] = None  # Official OpenAI API key
    PRIMARY_AI_PROVIDER: Literal["official", "maynor"] = "official"  # Default provider preference
    MAYNOR_API_KEY: Optional[str] = None  # MaynorAPI (OpenAI-compatible proxy) fallback
    MAYNOR_BASE_URL: str = "https://apipro.maynor1024.live"  # MaynorAPI base URL
    GOOGLE_API_KEY: Optional[str] = None  # Fallback (new name as of 2025-05)
    GEMINI_API_KEY: Optional[str] = None  # Fallback (deprecated)
    BROWSER_USE_API_KEY: Optional[str] = None  # Optional: For ChatBrowserUse if needed

    # Supabase Configuration
    SUPABASE_URL: str
    SUPABASE_ANON_KEY: str
    SUPABASE_SECRET_KEY: str
    SUPABASE_PUBLISHABLE_KEY: str
    SUPABASE_DB_URL: Optional[str] = None  # Postgres connection for LangGraph checkpointing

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

    # LLM Model Configuration (Maynor-compatible defaults; official OpenAI can override)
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
    ENABLE_VISION_ANALYSIS: bool = True  # Phase 4: Screenshot analysis via vision-capable LLM
    ENABLE_PLANNING: bool = True          # Phase 5: Strategic planning agent
    ENABLE_NAVIGATION_CONTROL: bool = False  # Phase 6: Intermittent LLM guidance (experimental)

    # Flow-managed runtime (PlanningFlow direct cutover)
    FLOW_MANAGED_RUNTIME: bool = True
    FLOW_MAX_ACTIONS_PER_STEP: int = 4
    FLOW_STEP_TIMEOUT_SEC: int = 120
    FLOW_PERSISTENCE_ENABLED: bool = True

    # CAPTCHA Bypass Configuration
    # FlareSolverr (self-hosted Cloudflare solver)
    FLARESOLVERR_URL: str = "http://localhost:8191/v1"
    FLARESOLVERR_ENABLED: bool = False
    FLARESOLVERR_TIMEOUT: int = 60000  # milliseconds

    # Browserless (stealth browser)
    BROWSERLESS_WS_URL: str = "ws://localhost:3001"
    BROWSERLESS_TOKEN: str = "chrome_token"
    BROWSERLESS_ENABLED: bool = False

    # CapSolver (paid API, cheapest)
    CAPSOLVER_API_KEY: Optional[str] = None
    CAPSOLVER_ENABLED: bool = False
    CAPSOLVER_EXTENSION_ENABLED: bool = False  # Auto-load CapSolver Chrome extension

    # 2Captcha (paid API, fallback)
    TWO_CAPTCHA_API_KEY: Optional[str] = None
    TWO_CAPTCHA_ENABLED: bool = False

    # AI Vision (uses existing LLM for image CAPTCHAs)
    AI_VISION_CAPTCHA_ENABLED: bool = False

    # Skyvern Cloud (paid API, CAPTCHA solving via cloud)
    SKYVERN_API_KEY: Optional[str] = None
    SKYVERN_ENABLED: bool = False
    SKYVERN_API_URL: str = "https://api.skyvern.com/api/v1"

    # Master CAPTCHA bypass toggle
    CAPTCHA_BYPASS_ENABLED: bool = False
    CAPTCHA_PRE_SOLVE: bool = True  # Pre-solve before agent starts
    CAPTCHA_MAX_TIMEOUT: int = 300  # Max seconds for solving (must be generous for 2Captcha human fallback)

    # GitHub Integration
    GITHUB_TOKEN: Optional[str] = None
    GITHUB_REPO: str = ""                    # "user/repo"
    GITHUB_ISSUES_ENABLED: bool = False
    GITHUB_PR_ENABLED: bool = False

    # Fix Generation
    AUTO_FIX_GENERATION: bool = True
    AUTO_FIX_MIN_SEVERITY: str = "P1"        # Auto-fix P0 and P1
    FIX_GENERATION_MODEL: str = "gpt-5.2"

    # Investigation Pipeline
    INVESTIGATION_ENABLED: bool = True
    INVESTIGATION_MODEL: str = "gpt-5.2"
    INVESTIGATION_MAX_TRACERS_PARALLEL: int = 10
    INVESTIGATION_TRACER_TIMEOUT_SEC: int = 60
    INVESTIGATION_AUTO_MERGE_ENABLED: bool = True
    INVESTIGATION_MEMORY_THRESHOLD: float = 0.9

    # Slack Integration (legacy — replaced by Telegram)
    SLACK_ENABLED: bool = False
    SLACK_DEFAULT_WEBHOOK_URL: str = ""
    SLACK_FRONTEND_WEBHOOK_URL: str = ""
    SLACK_BACKEND_WEBHOOK_URL: str = ""
    SLACK_UX_WEBHOOK_URL: str = ""
    SLACK_INFRA_WEBHOOK_URL: str = ""
    SLACK_MOBILE_WEBHOOK_URL: str = ""

    # Telegram Integration (live alerting)
    TELEGRAM_ENABLED: bool = False
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_DEFAULT_CHAT_ID: str = ""
    TELEGRAM_FRONTEND_CHAT_ID: str = ""
    TELEGRAM_BACKEND_CHAT_ID: str = ""
    TELEGRAM_UX_CHAT_ID: str = ""
    TELEGRAM_INFRA_CHAT_ID: str = ""
    TELEGRAM_MOBILE_CHAT_ID: str = ""

    # Google Auth (pre-login for CAPTCHA bypass on sites like Exness)
    GOOGLE_AUTH_ENABLED: bool = False
    GOOGLE_AUTH_PROFILE_DIR: str = ""  # defaults to backend/data/chrome_auth_profile
    GOOGLE_AUTH_COOKIES_FILE: str = ""  # defaults to backend/data/auth_cookies.json
    GOOGLE_AUTH_COOKIE_TTL_HOURS: int = 24

    # Sprint 1: Testing Intelligence
    ACCESSIBILITY_AUDIT_ENABLED: bool = True
    NETWORK_MONITOR_ENABLED: bool = True
    PERFORMANCE_MONITOR_ENABLED: bool = True
    COMPLETION_VERIFY_ENABLED: bool = True

    # GitHub App (for CI/CD — Sprint 2+)
    GITHUB_APP_ID: Optional[str] = None
    GITHUB_APP_PRIVATE_KEY_PATH: Optional[str] = None
    GITHUB_CLIENT_ID: Optional[str] = None
    GITHUB_CLIENT_SECRET: Optional[str] = None

    # Public URLs (for ngrok/production)
    BACKEND_PUBLIC_URL: str = ""     # e.g., https://xxx.ngrok-free.app
    FRONTEND_URL: str = "http://localhost:3000"

    # JWT Auth (Sprint 2+)
    JWT_SECRET_KEY: Optional[str] = None
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRY_HOURS: int = 168  # 1 week

    # CI/CD Pipeline (Sprint 2+)
    CI_BUILD_TIMEOUT: int = 300  # 5 minutes max build time
    CI_MAX_CONCURRENT_BUILDS: int = 3
    CI_WORK_DIR: str = ""  # defaults to system temp

    # APK Testing (Sprint 4, optional)
    APK_TESTING_ENABLED: bool = False
    ANDROID_HOME: Optional[str] = None
    APPIUM_HOST: str = "localhost"
    APPIUM_PORT: int = 4723

    @field_validator('LOG_LEVEL')
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """Validate log level is valid."""
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        v_upper = v.upper()
        if v_upper not in valid_levels:
            raise ValueError(f"LOG_LEVEL must be one of {valid_levels}")
        return v_upper

    @field_validator("PRIMARY_AI_PROVIDER", mode="before")
    @classmethod
    def validate_primary_ai_provider(cls, v: str) -> str:
        """Normalize and validate primary AI provider toggle."""
        if not isinstance(v, str):
            raise ValueError("PRIMARY_AI_PROVIDER must be 'official' or 'maynor'")
        normalized = v.strip().lower()
        if normalized not in {"official", "maynor"}:
            raise ValueError("PRIMARY_AI_PROVIDER must be 'official' or 'maynor'")
        return normalized

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

    def get_maynor_api_key(self) -> Optional[str]:
        """Get MaynorAPI key."""
        return self.MAYNOR_API_KEY

    def get_openai_api_key(self) -> Optional[str]:
        """Get official OpenAI API key."""
        return self.OPENAI_API_KEY

    def get_primary_ai_provider(self) -> Literal["official", "maynor"]:
        """Get primary AI provider preference."""
        return self.PRIMARY_AI_PROVIDER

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
