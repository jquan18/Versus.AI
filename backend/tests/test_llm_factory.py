import unittest
from contextlib import contextmanager
from unittest.mock import patch

from backend.models import LLMConfig, LLMProvider
import backend.utils.llm_factory as llm_factory_module


class _SettingsStub:
    def __init__(
        self,
        *,
        primary: str = "official",
        openai_key: str | None = None,
        maynor_key: str | None = None,
        google_key: str | None = None,
    ):
        self._primary = primary
        self._openai_key = openai_key
        self._maynor_key = maynor_key
        self._google_key = google_key
        self.MAYNOR_BASE_URL = "https://apipro.maynor1024.live"
        self.DEFAULT_LLM_MODEL = "kimi-k2.5"
        self.BROWSER_USE_API_KEY = None

    def get_primary_ai_provider(self):
        return self._primary

    def get_openai_api_key(self):
        return self._openai_key

    def get_maynor_api_key(self):
        return self._maynor_key

    def get_google_api_key(self):
        return self._google_key


class _FakeEncryptor:
    def decrypt(self, encrypted: str) -> str:
        return encrypted


class _FakeChatOpenAI:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class _FakeChatGoogle:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


@contextmanager
def _factory_with_patches(settings: _SettingsStub):
    with patch.object(llm_factory_module, "APIKeyEncryptor", _FakeEncryptor):
        with patch.object(llm_factory_module, "get_settings", lambda: settings):
            with patch.object(llm_factory_module, "ChatOpenAI", _FakeChatOpenAI):
                with patch.object(llm_factory_module, "ChatGoogle", _FakeChatGoogle):
                    yield llm_factory_module.LLMFactory()


class LLMFactoryTests(unittest.TestCase):
    def test_create_default_llm_prefers_official_openai_when_configured(self):
        settings = _SettingsStub(
            primary="official",
            openai_key="sk-official",
            maynor_key="mk-maynor",
        )
        with _factory_with_patches(settings) as factory:
            llm = factory.create_default_llm()

        self.assertIsInstance(llm, _FakeChatOpenAI)
        self.assertEqual("sk-official", llm.kwargs["api_key"])
        self.assertEqual("https://api.openai.com/v1", llm.kwargs["base_url"])
        self.assertNotIn("dont_force_structured_output", llm.kwargs)
        self.assertNotIn("add_schema_to_system_prompt", llm.kwargs)

    def test_create_default_llm_falls_back_to_maynor_when_official_key_missing(self):
        settings = _SettingsStub(
            primary="official",
            openai_key=None,
            maynor_key="mk-maynor",
        )
        with _factory_with_patches(settings) as factory:
            llm = factory.create_default_llm()

        self.assertIsInstance(llm, _FakeChatOpenAI)
        self.assertEqual("mk-maynor", llm.kwargs["api_key"])
        self.assertEqual("https://apipro.maynor1024.live/v1", llm.kwargs["base_url"])
        self.assertTrue(llm.kwargs["dont_force_structured_output"])
        self.assertTrue(llm.kwargs["add_schema_to_system_prompt"])

    def test_create_default_llm_prefers_maynor_when_toggle_requests_it(self):
        settings = _SettingsStub(
            primary="maynor",
            openai_key="sk-official",
            maynor_key="mk-maynor",
        )
        with _factory_with_patches(settings) as factory:
            llm = factory.create_default_llm()

        self.assertIsInstance(llm, _FakeChatOpenAI)
        self.assertEqual("mk-maynor", llm.kwargs["api_key"])
        self.assertEqual("https://apipro.maynor1024.live/v1", llm.kwargs["base_url"])
        self.assertTrue(llm.kwargs["dont_force_structured_output"])
        self.assertTrue(llm.kwargs["add_schema_to_system_prompt"])

    def test_create_default_llm_falls_back_to_official_when_maynor_missing(self):
        settings = _SettingsStub(
            primary="maynor",
            openai_key="sk-official",
            maynor_key=None,
        )
        with _factory_with_patches(settings) as factory:
            llm = factory.create_default_llm()

        self.assertIsInstance(llm, _FakeChatOpenAI)
        self.assertEqual("sk-official", llm.kwargs["api_key"])
        self.assertEqual("https://api.openai.com/v1", llm.kwargs["base_url"])
        self.assertNotIn("dont_force_structured_output", llm.kwargs)
        self.assertNotIn("add_schema_to_system_prompt", llm.kwargs)

    def test_create_default_llm_falls_back_to_google_when_openai_paths_unavailable(self):
        settings = _SettingsStub(
            primary="official",
            openai_key=None,
            maynor_key=None,
            google_key="gk-google",
        )
        with _factory_with_patches(settings) as factory:
            llm = factory.create_default_llm()

        self.assertIsInstance(llm, _FakeChatGoogle)
        self.assertEqual("gk-google", llm.kwargs["api_key"])
        self.assertEqual("gemini-2.0-flash", llm.kwargs["model"])

    def test_create_llm_with_explicit_maynor_url_enables_proxy_compat_mode(self):
        settings = _SettingsStub(
            primary="official",
            openai_key="sk-official",
            maynor_key="mk-maynor",
        )
        llm_config = LLMConfig(
            provider=LLMProvider.OPENAI,
            model="kimi-k2.5",
            base_url="https://apipro.maynor1024.live/v1",
        )

        with _factory_with_patches(settings) as factory:
            llm = factory.create_llm(llm_config)

        self.assertIsInstance(llm, _FakeChatOpenAI)
        self.assertEqual("mk-maynor", llm.kwargs["api_key"])
        self.assertEqual("https://apipro.maynor1024.live/v1", llm.kwargs["base_url"])
        self.assertTrue(llm.kwargs["dont_force_structured_output"])
        self.assertTrue(llm.kwargs["add_schema_to_system_prompt"])

    def test_create_llm_with_explicit_official_url_keeps_structured_output_enabled(self):
        settings = _SettingsStub(
            primary="maynor",
            openai_key="sk-official",
            maynor_key="mk-maynor",
        )
        llm_config = LLMConfig(
            provider=LLMProvider.OPENAI,
            model="gpt-4.1-mini",
            base_url="https://api.openai.com/v1",
        )

        with _factory_with_patches(settings) as factory:
            llm = factory.create_llm(llm_config)

        self.assertIsInstance(llm, _FakeChatOpenAI)
        self.assertEqual("sk-official", llm.kwargs["api_key"])
        self.assertEqual("https://api.openai.com/v1", llm.kwargs["base_url"])
        self.assertNotIn("dont_force_structured_output", llm.kwargs)
        self.assertNotIn("add_schema_to_system_prompt", llm.kwargs)

    def test_create_default_llm_raises_when_no_provider_keys_exist(self):
        settings = _SettingsStub(
            primary="official",
            openai_key=None,
            maynor_key=None,
            google_key=None,
        )
        with _factory_with_patches(settings) as factory:
            with self.assertRaises(ValueError):
                factory.create_default_llm()


class _FakeAsyncOpenAI:
    def __init__(self, api_key=None, base_url=None, **kwargs):
        self.api_key = api_key
        self.base_url = base_url


class LLMFactoryAsyncClientTests(unittest.TestCase):
    def test_get_primary_async_client_returns_official_when_preferred(self):
        settings = _SettingsStub(
            primary="official",
            openai_key="sk-official",
            maynor_key="mk-maynor"
        )
        with _factory_with_patches(settings) as factory:
             with patch("openai.AsyncOpenAI", _FakeAsyncOpenAI):
                client = factory.get_primary_async_client()

        self.assertIsInstance(client, _FakeAsyncOpenAI)
        self.assertEqual("sk-official", client.api_key)
        self.assertEqual("https://api.openai.com/v1", client.base_url)

    def test_get_primary_async_client_returns_maynor_when_preferred(self):
        settings = _SettingsStub(
            primary="maynor",
            openai_key="sk-official",
            maynor_key="mk-maynor"
        )
        with _factory_with_patches(settings) as factory:
             with patch("openai.AsyncOpenAI", _FakeAsyncOpenAI):
                client = factory.get_primary_async_client()

        self.assertIsInstance(client, _FakeAsyncOpenAI)
        self.assertEqual("mk-maynor", client.api_key)
        self.assertEqual("https://apipro.maynor1024.live/v1", client.base_url)

    def test_get_primary_async_client_falls_back_to_official_if_maynor_missing(self):
        settings = _SettingsStub(
            primary="maynor",
            openai_key="sk-official",
            maynor_key=None
        )
        with _factory_with_patches(settings) as factory:
             with patch("openai.AsyncOpenAI", _FakeAsyncOpenAI):
                client = factory.get_primary_async_client()

        self.assertIsInstance(client, _FakeAsyncOpenAI)
        self.assertEqual("sk-official", client.api_key)
        self.assertEqual("https://api.openai.com/v1", client.base_url)

    def test_get_primary_async_client_falls_back_to_maynor_if_official_missing(self):
        settings = _SettingsStub(
            primary="official",
            openai_key=None,
            maynor_key="mk-maynor"
        )
        with _factory_with_patches(settings) as factory:
             with patch("openai.AsyncOpenAI", _FakeAsyncOpenAI):
                client = factory.get_primary_async_client()

        self.assertIsInstance(client, _FakeAsyncOpenAI)
        self.assertEqual("mk-maynor", client.api_key)
        self.assertEqual("https://apipro.maynor1024.live/v1", client.base_url)

    def test_get_primary_async_client_returns_none_if_no_keys(self):
        settings = _SettingsStub(
            primary="official",
            openai_key=None,
            maynor_key=None
        )
        with _factory_with_patches(settings) as factory:
             with patch("openai.AsyncOpenAI", _FakeAsyncOpenAI):
                client = factory.get_primary_async_client()

        self.assertIsNone(client)


if __name__ == "__main__":
    unittest.main()
