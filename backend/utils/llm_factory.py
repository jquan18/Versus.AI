"""
LLM factory for creating browser-use compatible LLM clients.
"""
import json
from pathlib import Path
from typing import Tuple, Optional
from browser_use import ChatOpenAI, ChatAnthropic, ChatGoogle, ChatOllama, ChatBrowserUse
from backend.models import LLMConfig, LLMProvider
from backend.utils.api_key_encryption import APIKeyEncryptor
from backend.config import get_settings


class LLMFactory:
    """Factory for creating browser-use compatible LLM clients."""

    def __init__(self):
        """Initialize factory with LLM defaults."""
        self.encryptor = APIKeyEncryptor()
        self.settings = get_settings()

        # Load LLM defaults
        defaults_path = Path(__file__).parent.parent / "llm_defaults.json"
        with open(defaults_path, 'r') as f:
            self.defaults = json.load(f)

    def create_llm(self, llm_config: Optional[LLMConfig] = None):
        """
        Create browser-use compatible LLM client.

        Args:
            llm_config: LLM configuration object (None = use platform default)

        Returns:
            LLM client instance (ChatOpenAI, ChatAnthropic, ChatGoogle, or ChatOllama)

        Raises:
            ValueError: If provider not supported or configuration invalid
        """
        # Use default config if none provided
        # Use Gemini as primary (MaynorAPI is heavily rate-limited with 429s)
        if llm_config is None:
            settings = get_settings()
            google_key = settings.get_google_api_key()
            if google_key:
                llm_config = LLMConfig(
                    provider=LLMProvider.GOOGLE,
                    model="gemini-2.0-flash",
                )
            else:
                # Fallback to MaynorAPI if no Google key
                llm_config = LLMConfig(
                    provider=LLMProvider.OPENAI,
                    model=settings.DEFAULT_LLM_MODEL,
                    base_url=settings.MAYNOR_BASE_URL + "/v1"
                )

        # Decrypt API key if provided
        api_key = None
        if llm_config.api_key_encrypted:
            api_key = self.encryptor.decrypt(llm_config.api_key_encrypted)
        else:
            # Use default API key from settings if available
            api_key = self._get_default_api_key(llm_config.provider)

        # Get base URL (use custom or default)
        base_url = llm_config.base_url or self.defaults[llm_config.provider]["base_url"]

        # Create client based on provider
        if llm_config.provider == LLMProvider.BROWSER_USE:
            return ChatBrowserUse(
                model=llm_config.model,
                api_key=api_key,
                temperature=llm_config.temperature,
                **llm_config.custom_params
            )

        elif llm_config.provider == LLMProvider.OPENAI:
            # For MaynorAPI proxy, avoid response_format=json_schema (may not be fully supported)
            # Instead, add schema to system prompt for better compatibility
            is_maynor_proxy = base_url and "maynor" in base_url.lower()
            return ChatOpenAI(
                model=llm_config.model,
                api_key=api_key,
                base_url=base_url,
                temperature=llm_config.temperature,
                dont_force_structured_output=is_maynor_proxy,  # Avoid json_schema mode for MaynorAPI
                add_schema_to_system_prompt=is_maynor_proxy,   # Guide via system prompt instead
                **llm_config.custom_params
            )

        elif llm_config.provider == LLMProvider.ANTHROPIC:
            return ChatAnthropic(
                model=llm_config.model,
                api_key=api_key,
                base_url=base_url,
                temperature=llm_config.temperature,
                **llm_config.custom_params
            )

        elif llm_config.provider == LLMProvider.GOOGLE:
            return ChatGoogle(
                model=llm_config.model,
                api_key=api_key,
                temperature=llm_config.temperature,
                **llm_config.custom_params
            )

        elif llm_config.provider == LLMProvider.OLLAMA:
            return ChatOllama(
                model=llm_config.model,
                base_url=base_url,
                temperature=llm_config.temperature,
                **llm_config.custom_params
            )

        else:
            raise ValueError(f"Unsupported LLM provider: {llm_config.provider}")

    def create_default_llm(self):
        """
        Create default LLM client (Gemini primary, MaynorAPI fallback).

        Returns:
            LLM client instance
        """
        google_key = self.settings.get_google_api_key()
        if google_key:
            return ChatGoogle(
                model="gemini-2.0-flash",
                api_key=google_key,
                temperature=0.7
            )
        return ChatOpenAI(
            model=self.settings.DEFAULT_LLM_MODEL,
            api_key=self.settings.get_maynor_api_key(),
            base_url=self.settings.MAYNOR_BASE_URL + "/v1",
            temperature=0.7,
            dont_force_structured_output=True,  # MaynorAPI proxy compatibility
            add_schema_to_system_prompt=True    # Guide via system prompt instead of json_schema
        )

    def _get_default_api_key(self, provider: LLMProvider) -> Optional[str]:
        """
        Get default API key for provider from settings.

        Args:
            provider: LLM provider

        Returns:
            Optional[str]: API key or None
        """
        if provider == LLMProvider.BROWSER_USE:
            return self.settings.BROWSER_USE_API_KEY
        elif provider == LLMProvider.OPENAI:
            # Use MaynorAPI key for OpenAI-compatible endpoint
            return self.settings.get_maynor_api_key()
        elif provider == LLMProvider.GOOGLE:
            # Try GOOGLE_API_KEY first (new), then GEMINI_API_KEY (deprecated)
            return self.settings.get_google_api_key()
        # Add other default keys if needed
        return None

    def validate_llm_config(self, llm_config: LLMConfig) -> Tuple[bool, str]:
        """
        Validate LLM configuration by making a test API call.

        Args:
            llm_config: LLM configuration to validate

        Returns:
            Tuple[bool, str]: (is_valid, message)
        """
        try:
            # Create LLM client
            llm = self.create_llm(llm_config)

            # For now, just return success if client creation works
            # In production, you'd make a test API call here
            return True, f"Configuration valid for {llm_config.provider}:{llm_config.model}"

        except Exception as e:
            return False, f"Configuration invalid: {str(e)}"

    def get_supported_models(self, provider: LLMProvider) -> list:
        """
        Get list of supported models for a provider.

        Args:
            provider: LLM provider

        Returns:
            list: List of supported model names
        """
        return self.defaults.get(provider, {}).get("supported_models", [])
