"""
Persona models for AI agent configuration.
"""
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict
from .llm_config import LLMConfig


class BrowserConfig(BaseModel):
    """Browser behavior configuration for persona."""

    step_timeout: int = Field(120, ge=1, le=300, description="Timeout per step in seconds")
    max_steps: int = Field(25, ge=1, le=100, description="Maximum steps before agent gives up")
    max_failures: int = Field(5, ge=1, le=10, description="Maximum consecutive failures before quit")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "step_timeout": 120,
                "max_steps": 25,
                "max_failures": 5
            }
        }
    )


class Persona(BaseModel):
    """
    Persona model representing an AI agent with specific traits and behavior.
    """

    id: str = Field(..., description="Unique identifier")
    name: str = Field(..., description="Persona name (e.g., Margaret)")
    age: int = Field(..., ge=1, le=120, description="Persona age")
    archetype: str = Field(..., description="Archetype template (speed_focused, accessibility_focused, etc.)")
    icon: str = Field(..., description="Emoji icon representing persona")
    enabled: bool = Field(True, description="Whether persona is active for tests")
    quit_threshold: int = Field(..., ge=0, le=10, description="Metric value at which agent quits")
    metric_name: str = Field(..., description="Name of metric tracked (frustration, impatience, alarm_level)")
    traits: str = Field(..., description="Description of persona traits and characteristics")
    triggers: List[str] = Field(..., description="List of UX issues that trigger persona")
    browser_config: BrowserConfig = Field(..., description="Browser behavior configuration")
    llm_config: Optional[LLMConfig] = Field(None, description="Optional custom LLM configuration")
    created_at: Optional[datetime] = Field(None, description="Timestamp when persona was created")
    updated_at: Optional[datetime] = Field(None, description="Timestamp when persona was last updated")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "margaret_67_retiree",
                "name": "Margaret",
                "age": 67,
                "archetype": "accessibility_focused",
                "icon": "👵",
                "enabled": True,
                "quit_threshold": 8,
                "metric_name": "frustration",
                "traits": "Mild presbyopia, needs 16px+ text. Low digital literacy. Expects clear labels.",
                "triggers": ["text < 16px", "financial jargon", "hidden buttons"],
                "browser_config": {
                    "step_timeout": 120,
                    "max_steps": 30,
                    "max_failures": 3
                },
                "llm_config": None
            }
        }
    )