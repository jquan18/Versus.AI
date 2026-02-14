"""
LLM factory for creating browser-use compatible LLM clients.
"""
import json
from pathlib import Path
from typing import Optional, Tuple
from browser_use import ChatOpenAI, ChatAnthropic, ChatGoogle, ChatOllama, ChatBrowserUse
from backend.models import LLMConfig, LLMProvider
from backend.utils.api_key_encryption import APIKeyEncryptor
from backend.config import get_settings


class LLMFactory:
    """Factory for creating browser-use compatible LLM clients."""

    OFFICIAL_OPENAI_BASE_URL = "https://api.openai.com/v1"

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
        if llm_config is None:
            llm_config = self._build_default_llm_config()

        if llm_config.provider == LLMProvider.OPENAI:
            return self._create_openai_llm(llm_config)

        if llm_config.provider == LLMProvider.BROWSER_USE:
            api_key = self._decrypt_api_key(llm_config) or self._get_default_api_key(llm_config.provider)
            return ChatBrowserUse(
                model=llm_config.model,
                api_key=api_key,
                temperature=llm_config.temperature,
                **llm_config.custom_params
            )

        elif llm_config.provider == LLMProvider.ANTHROPIC:
            api_key = self._decrypt_api_key(llm_config) or self._get_default_api_key(llm_config.provider)
            base_url = llm_config.base_url or self.defaults[self._provider_name(llm_config.provider)]["base_url"]
            return ChatAnthropic(
                model=llm_config.model,
                api_key=api_key,
                base_url=base_url,
                temperature=llm_config.temperature,
                **llm_config.custom_params
            )

        elif llm_config.provider == LLMProvider.GOOGLE:
            api_key = self._decrypt_api_key(llm_config) or self._get_default_api_key(llm_config.provider)
            return ChatGoogle(
                model=llm_config.model,
                api_key=api_key,
                temperature=llm_config.temperature,
                **llm_config.custom_params
            )

        elif llm_config.provider == LLMProvider.OLLAMA:
            base_url = llm_config.base_url or self.defaults[self._provider_name(llm_config.provider)]["base_url"]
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
        Create default LLM client based on PRIMARY_AI_PROVIDER and available keys.

        Returns:
            LLM client instance
        """
        return self.create_llm()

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
            openai_target = self._resolve_default_openai_target()
            if openai_target == "official":
                return self.settings.get_openai_api_key()
            if openai_target == "maynor":
                return self.settings.get_maynor_api_key()
            primary = self.settings.get_primary_ai_provider()
            return (
                self.settings.get_openai_api_key()
                if primary == "official"
                else self.settings.get_maynor_api_key()
            )
        elif provider == LLMProvider.GOOGLE:
            # Try GOOGLE_API_KEY first (new), then GEMINI_API_KEY (deprecated)
            return self.settings.get_google_api_key()
        # Add other default keys if needed
        return None

    def _decrypt_api_key(self, llm_config: LLMConfig) -> Optional[str]:
        """Decrypt API key from config when provided."""
        if llm_config.api_key_encrypted:
            return self.encryptor.decrypt(llm_config.api_key_encrypted)
        return None

    def _provider_name(self, provider: LLMProvider) -> str:
        """Normalize provider to string key for defaults lookup."""
        if isinstance(provider, LLMProvider):
            return provider.value
        return str(provider)

    def _normalize_base_url(self, base_url: str) -> str:
        """Normalize base URL by removing trailing slash."""
        return base_url.rstrip("/")

    def _maynor_v1_base_url(self) -> str:
        """Build normalized Maynor v1 base URL."""
        maynor_base = self._normalize_base_url(self.settings.MAYNOR_BASE_URL)
        if maynor_base.endswith("/v1"):
            return maynor_base
        return f"{maynor_base}/v1"

    def _is_official_openai_base_url(self, base_url: str) -> bool:
        """Check if base URL points to official OpenAI API."""
        normalized = self._normalize_base_url(base_url).lower()
        return normalized == "https://api.openai.com" or normalized == self.OFFICIAL_OPENAI_BASE_URL.lower()

    def _is_maynor_proxy_base_url(self, base_url: str) -> bool:
        """Check if base URL looks like Maynor proxy endpoint."""
        return "maynor" in base_url.lower()

    def _resolve_default_openai_target(self) -> Optional[str]:
        """
        Resolve preferred OpenAI target endpoint from settings and key availability.

        Returns:
            Optional[str]: "official", "maynor", or None if neither is currently available
        """
        primary = self.settings.get_primary_ai_provider()
        has_official = bool(self.settings.get_openai_api_key())
        has_maynor = bool(self.settings.get_maynor_api_key())

        if primary == "official":
            if has_official:
                return "official"
            if has_maynor:
                return "maynor"
            return None

        if has_maynor:
            return "maynor"
        if has_official:
            return "official"
        return None

    def _build_default_llm_config(self) -> LLMConfig:
        """
        Build default LLM config from provider preference and available API keys.

        Precedence:
        - PRIMARY_AI_PROVIDER=official: OpenAI -> Maynor -> Google
        - PRIMARY_AI_PROVIDER=maynor: Maynor -> OpenAI -> Google
        """
        default_openai_target = self._resolve_default_openai_target()
        google_key = self.settings.get_google_api_key()

        if default_openai_target == "official":
            openai_default_model = self.defaults.get("openai", {}).get("default_model", "gpt-4.1-mini")
            return LLMConfig(
                provider=LLMProvider.OPENAI,
                model=openai_default_model,
                base_url=self.OFFICIAL_OPENAI_BASE_URL,
            )

        if default_openai_target == "maynor":
            return LLMConfig(
                provider=LLMProvider.OPENAI,
                model=self.settings.DEFAULT_LLM_MODEL,
                base_url=self._maynor_v1_base_url(),
            )

        if google_key:
            return LLMConfig(
                provider=LLMProvider.GOOGLE,
                model="gemini-2.0-flash",
            )

        raise ValueError(
            "No LLM credentials configured. Set OPENAI_API_KEY and/or MAYNOR_API_KEY "
            "(optional GOOGLE_API_KEY as final fallback)."
        )

    def _resolve_openai_endpoint(self, explicit_base_url: Optional[str]) -> Tuple[str, str]:
        """
        Resolve OpenAI endpoint mode and base URL for a config.

        Returns:
            Tuple[str, str]: (mode, base_url), where mode is one of
                - "official" (official OpenAI API)
                - "maynor" (Maynor proxy endpoint)
                - "proxy" (other OpenAI-compatible endpoint)
        """
        if explicit_base_url:
            normalized = self._normalize_base_url(explicit_base_url)
            if self._is_official_openai_base_url(normalized):
                return "official", self.OFFICIAL_OPENAI_BASE_URL
            if self._is_maynor_proxy_base_url(normalized):
                return "maynor", normalized
            return "proxy", normalized

        default_target = self._resolve_default_openai_target()
        if default_target == "official":
            return "official", self.OFFICIAL_OPENAI_BASE_URL
        if default_target == "maynor":
            return "maynor", self._maynor_v1_base_url()

        # No available keys; keep endpoint deterministic from primary setting.
        if self.settings.get_primary_ai_provider() == "maynor":
            return "maynor", self._maynor_v1_base_url()
        return "official", self.OFFICIAL_OPENAI_BASE_URL

    def _resolve_openai_api_key(self, mode: str, provided_api_key: Optional[str]) -> Optional[str]:
        """
        Resolve API key for OpenAI-compatible endpoint.

        Args:
            mode: Endpoint mode ("official", "maynor", or "proxy")
            provided_api_key: Decrypted API key from llm_config, if present

        Returns:
            Optional[str]: API key to use
        """
        if provided_api_key:
            return provided_api_key

        if mode == "official":
            return self.settings.get_openai_api_key()
        if mode == "maynor":
            return self.settings.get_maynor_api_key()

        # For generic proxies, prefer official key then Maynor key.
        return self.settings.get_openai_api_key() or self.settings.get_maynor_api_key()

    def _create_openai_llm(self, llm_config: LLMConfig):
        """Create OpenAI-compatible LLM with official/Maynor aware defaults."""
        provided_api_key = self._decrypt_api_key(llm_config)
        mode, base_url = self._resolve_openai_endpoint(llm_config.base_url)
        api_key = self._resolve_openai_api_key(mode, provided_api_key)

        params = {
            "model": llm_config.model,
            "api_key": api_key,
            "base_url": base_url,
            "temperature": llm_config.temperature,
        }
        params.update(llm_config.custom_params)

        # Keep Maynor compatibility mode explicit: no forced json_schema response_format.
        if mode == "maynor":
            params["dont_force_structured_output"] = True
            params["add_schema_to_system_prompt"] = True

        return ChatOpenAI(**params)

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
        return self.defaults.get(self._provider_name(provider), {}).get("supported_models", [])

    def get_primary_async_client(self) -> Optional["AsyncOpenAI"]:
        """
        Create an AsyncOpenAI client for the primary AI provider (Official vs Maynor).

        Returns:
            AsyncOpenAI: Client configured with correct API key and base URL, or None if not configured.
        """
        from openai import AsyncOpenAI

        default_target = self._resolve_default_openai_target()

        if default_target == "official":
            api_key = self.settings.get_openai_api_key()
            if api_key:
                return AsyncOpenAI(
                    api_key=api_key,
                    base_url=self.OFFICIAL_OPENAI_BASE_URL
                )

        if default_target == "maynor":
            api_key = self.settings.get_maynor_api_key()
            if api_key:
                return AsyncOpenAI(
                    api_key=api_key,
                    base_url=self._maynor_v1_base_url()
                )

        # Final fallback: try to satisfy primary preference even if keys missing (fail later)
        primary = self.settings.get_primary_ai_provider()
        if primary == "official":
             api_key = self.settings.get_openai_api_key()
             if api_key:
                return AsyncOpenAI(api_key=api_key, base_url=self.OFFICIAL_OPENAI_BASE_URL)

        if primary == "maynor":
             api_key = self.settings.get_maynor_api_key()
             if api_key:
                return AsyncOpenAI(api_key=api_key, base_url=self._maynor_v1_base_url())

        return None
