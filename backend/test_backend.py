"""
Comprehensive backend testing script for Versus.AI
"""
import sys
import asyncio
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.config import get_settings
from backend.models import Persona, LLMConfig, LLMProvider, TestConfig, TestTarget
from backend.utils import (
    PersonaRepository,
    LLMFactory,
    APIKeyEncryptor,
    PersonaPromptBuilder
)

def test_config():
    """Test configuration loading."""
    print("\n=== Testing Configuration ===")
    try:
        settings = get_settings()
        assert (settings.get_openai_api_key() or settings.get_maynor_api_key()), (
            "No LLM API key configured. Set OPENAI_API_KEY or MAYNOR_API_KEY."
        )
        assert settings.SUPABASE_URL, "SUPABASE_URL not set"
        assert settings.SUPABASE_SECRET_KEY, "SUPABASE_SECRET_KEY not set"
        print("✓ Configuration loaded successfully")
        print(f"  - Supabase URL: {settings.SUPABASE_URL}")
        print(f"  - Debug mode: {settings.DEBUG}")
        print(f"  - Headless: {settings.HEADLESS}")
        return True
    except Exception as e:
        print(f"❌ Configuration test failed: {e}")
        return False


def test_persona_repository():
    """Test PersonaRepository CRUD operations."""
    print("\n=== Testing PersonaRepository ===")
    try:
        repo = PersonaRepository()

        # List personas
        personas = repo.list_personas()
        print(f"✓ Found {len(personas)} personas in database")
        for p in personas:
            print(f"  - {p.name} ({p.icon}) - {p.archetype}")

        # Get single persona
        if personas:
            persona = repo.get_persona(personas[0].id)
            assert persona is not None, "Failed to get persona by ID"
            print(f"✓ Retrieved persona: {persona.name}")

        # Test enabled filter
        enabled = repo.list_personas(enabled_only=True)
        print(f"✓ Found {len(enabled)} enabled personas")

        return True
    except Exception as e:
        print(f"❌ PersonaRepository test failed: {e}")
        return False


def test_llm_factory():
    """Test LLM factory with different providers."""
    print("\n=== Testing LLM Factory ===")
    try:
        factory = LLMFactory()

        # Test with platform default (OpenAI official or Maynor based on settings)
        llm = factory.create_llm(None)
        print(f"✓ Created default LLM: {type(llm).__name__}")

        # Test with explicit OpenAI config
        openai_config = LLMConfig(
            provider=LLMProvider.OPENAI,
            model="gpt-4.1-mini",
            temperature=0.7,
        )
        llm_openai = factory.create_llm(openai_config)
        print(f"✓ Created OpenAI LLM: {type(llm_openai).__name__}")

        return True
    except Exception as e:
        print(f"❌ LLM Factory test failed: {e}")
        return False


def test_api_key_encryption():
    """Test API key encryption/decryption."""
    print("\n=== Testing API Key Encryption ===")
    try:
        encryptor = APIKeyEncryptor()

        # Test encryption
        test_key = "test_api_key_12345"
        encrypted = encryptor.encrypt(test_key)
        print(f"✓ Encrypted API key (length: {len(encrypted)})")

        # Test decryption
        decrypted = encryptor.decrypt(encrypted)
        assert decrypted == test_key, "Decryption failed"
        print(f"✓ Decrypted API key matches original")

        return True
    except Exception as e:
        print(f"❌ API Key Encryption test failed: {e}")
        return False


def test_persona_prompt_builder():
    """Test PersonaPromptBuilder."""
    print("\n=== Testing PersonaPromptBuilder ===")
    try:
        repo = PersonaRepository()
        personas = repo.list_personas()

        if not personas:
            print("⚠ No personas found, skipping test")
            return True

        builder = PersonaPromptBuilder()
        persona = personas[0]

        # Build prompt
        prompt = builder.build_prompt(persona)
        print(f"✓ Built prompt for {persona.name}")
        print(f"  - Prompt length: {len(prompt)} chars")
        print(f"  - Contains name: {persona.name in prompt}")
        print(f"  - Contains traits: {persona.traits[:30] in prompt}")

        # Get archetype config
        config = builder.get_archetype_config(persona.archetype)
        if config:
            print(f"✓ Retrieved archetype config for {persona.archetype}")

        # List archetypes
        archetypes = builder.list_archetypes()
        print(f"✓ Available archetypes: {', '.join(archetypes)}")

        return True
    except Exception as e:
        print(f"❌ PersonaPromptBuilder test failed: {e}")
        return False


def test_models():
    """Test Pydantic models validation."""
    print("\n=== Testing Pydantic Models ===")
    try:
        # Test TestConfig
        config = TestConfig(
            targets=[
                TestTarget(url="https://deriv.com/signup", name="Deriv", is_control=True),
                TestTarget(url="https://my.exness.com/accounts/sign-up", name="Exness"),
            ],
            network_profile="4G",
            enabled_persona_ids=["margaret_67_retiree"]
        )
        print(f"✓ TestConfig validation passed")
        print(f"  - Network profile: {config.network_profile}")

        # Test LLMConfig
        llm_config = LLMConfig(
            provider=LLMProvider.OPENAI,
            model="gpt-4.1-mini"
        )
        print(f"✓ LLMConfig validation passed")
        print(f"  - Provider: {llm_config.provider}")
        print(f"  - Model: {llm_config.model}")

        return True
    except Exception as e:
        print(f"❌ Models test failed: {e}")
        return False


def main():
    """Run all tests."""
    print("=" * 60)
    print("Versus.AI Backend Test Suite")
    print("=" * 60)

    results = []

    # Run tests
    results.append(("Configuration", test_config()))
    results.append(("Persona Repository", test_persona_repository()))
    results.append(("LLM Factory", test_llm_factory()))
    results.append(("API Key Encryption", test_api_key_encryption()))
    results.append(("Persona Prompt Builder", test_persona_prompt_builder()))
    results.append(("Pydantic Models", test_models()))

    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status} - {name}")

    print(f"\nTotal: {passed}/{total} tests passed")

    if passed == total:
        print("\n🎉 All tests passed!")
        return 0
    else:
        print(f"\n⚠️  {total - passed} test(s) failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
