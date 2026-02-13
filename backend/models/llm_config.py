"""
LLM configuration models for multi-provider support.
"""
from enum import Enum
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


class LLMProvider(str, Enum):
    """Supported LLM providers."""
    BROWSER_USE = "browser_use"  # Recommended: 3-5x faster, optimized for browser automation
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    OLLAMA = "ollama"


class LLMConfig(BaseModel):
    """Configuration for LLM provider per persona."""

    provider: LLMProvider
    model: str
    api_key_encrypted: Optional[str] = Field(None, description="Encrypted API key")
    base_url: Optional[str] = Field(None, description="Custom base URL for self-hosted or proxy endpoints")
    temperature: float = Field(0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(2048, gt=0)
    use_vision: bool = Field(True, description="Enable vision capabilities")
    custom_params: Dict[str, Any] = Field(default_factory=dict, description="Additional provider-specific parameters")

    model_config = ConfigDict(
        use_enum_values=True,
        json_schema_extra={
            "example": {
                "provider": "openai",
                "model": "gpt-4o",
                "api_key_encrypted": "gAAAAABh1...",
                "base_url": "https://api.openai.com/v1",
                "temperature": 0.7,
                "max_tokens": 2048,
                "use_vision": True,
                "custom_params": {}
            }
        }
    )
