"""
Verify browser-use API supports shared browser architecture.
Run this before implementing Phase 1-5.
"""
import asyncio
import os
from browser_use import Browser, Agent, ChatOpenAI
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

async def test_shared_browser():
    """Test 1: Verify browser_session parameter exists."""
    print("Test 1: Checking browser_session parameter...")

    browser = Browser(keep_alive=True, headless=True)
    await browser.start()

    # Get API key from environment
    api_key = os.getenv("OPENAI_API_KEY") or os.getenv("MAYNOR_API_KEY")
    if not api_key:
        print("✗ No API key found in environment (OPENAI_API_KEY or MAYNOR_API_KEY)")
        await browser.kill()
        return False

    # Use an OpenAI-compatible model (official or proxy)
    model = os.getenv("DEFAULT_LLM_MODEL") or "gpt-4.1-mini"
    base_url = os.getenv("OPENAI_BASE_URL")  # optional
    llm = ChatOpenAI(model=model, api_key=api_key, base_url=base_url) if base_url else ChatOpenAI(model=model, api_key=api_key)

    try:
        # Test if Agent accepts browser_session parameter
        agent = Agent(
            task="Navigate to example.com",
            llm=llm,
            browser_session=browser  # KEY: Does this parameter exist?
        )
        print("✓ browser_session parameter accepted")

        # Don't run, just verify parameter works
        await browser.kill()
        return True
    except TypeError as e:
        print(f"✗ browser_session parameter failed: {e}")
        await browser.kill()
        return False

async def test_cdp_access():
    """Test 2: Verify CDP session access."""
    print("\nTest 2: Checking CDP session access...")

    browser = Browser(keep_alive=True, headless=True)
    await browser.start()

    try:
        # Check if browser has CDP access methods
        # Try different methods to access CDP
        if hasattr(browser, 'get_or_create_cdp_session'):
            cdp_session = await browser.get_or_create_cdp_session()
            print(f"✓ CDP session created via get_or_create_cdp_session: {type(cdp_session)}")
        elif hasattr(browser, 'get_cdp_session'):
            cdp_session = await browser.get_cdp_session()
            print(f"✓ CDP session created via get_cdp_session: {type(cdp_session)}")
        elif hasattr(browser, 'cdp_session'):
            cdp_session = browser.cdp_session
            print(f"✓ CDP session accessible via cdp_session property: {type(cdp_session)}")
        else:
            print("✗ No CDP session method found")
            print(f"   Available methods: {[m for m in dir(browser) if not m.startswith('_')]}")
            await browser.kill()
            return False

        # Verify cdp_client exists
        if hasattr(cdp_session, 'cdp_client'):
            print("✓ cdp_client accessible")
        elif hasattr(cdp_session, 'send'):
            print("✓ CDP session has 'send' method (alternative to cdp_client)")
        else:
            print(f"⚠ CDP session methods: {[m for m in dir(cdp_session) if not m.startswith('_')]}")

        await browser.kill()
        return True
    except Exception as e:
        print(f"✗ CDP access failed: {e}")
        import traceback
        traceback.print_exc()
        await browser.kill()
        return False

async def main():
    print("=" * 60)
    print("browser-use API Verification Script")
    print("=" * 60)

    test1_passed = await test_shared_browser()
    test2_passed = await test_cdp_access()

    print("\n" + "=" * 60)
    if test1_passed and test2_passed:
        print("✓ All verification tests passed!")
        print("Safe to proceed with implementation.")
    else:
        print("✗ Some tests failed.")
        print("Review browser-use documentation before proceeding.")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(main())
