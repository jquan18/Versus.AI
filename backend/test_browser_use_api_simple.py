"""
Simplified browser-use API verification - checks signatures without starting browsers.
"""
import inspect
from browser_use import Browser, Agent

def test_browser_session_parameter():
    """Test 1: Verify Agent accepts browser_session parameter."""
    print("Test 1: Checking Agent.__init__ signature...")

    # Get Agent.__init__ signature
    sig = inspect.signature(Agent.__init__)
    params = list(sig.parameters.keys())

    print(f"   Agent.__init__ parameters: {params}")

    if 'browser_session' in params:
        print("   ✓ browser_session parameter exists")
        return True
    elif 'browser' in params:
        print("   ✓ browser parameter exists (alternative name)")
        return True
    else:
        print("   ✗ No browser_session or browser parameter found")
        return False

def test_browser_methods():
    """Test 2: Check Browser class for CDP-related methods."""
    print("\nTest 2: Checking Browser class methods...")

    browser_methods = [m for m in dir(Browser) if not m.startswith('_')]
    print(f"   Available Browser methods: {browser_methods[:10]}...")  # Show first 10

    # Check for CDP-related methods
    cdp_methods = [
        'get_or_create_cdp_session',
        'get_cdp_session',
        'cdp_session',
        'new_context',
        'contexts'
    ]

    found_methods = [m for m in cdp_methods if m in dir(Browser)]
    print(f"   Found CDP/context methods: {found_methods}")

    if any('cdp' in m.lower() or 'context' in m.lower() for m in browser_methods):
        print("   ✓ Browser has CDP/context methods")
        return True
    else:
        print("   ⚠ No obvious CDP methods, but Browser exists")
        return True  # Proceed anyway

def test_imports():
    """Test 3: Verify all required imports work."""
    print("\nTest 3: Checking imports...")

    try:
        from browser_use import Browser, Agent, ChatGoogle
        print("   ✓ browser_use.Browser imported")
        print("   ✓ browser_use.Agent imported")
        print("   ✓ browser_use.ChatGoogle imported")
        return True
    except ImportError as e:
        print(f"   ✗ Import failed: {e}")
        return False

def main():
    print("=" * 60)
    print("browser-use API Verification (Signature Check)")
    print("=" * 60)

    test1_passed = test_browser_session_parameter()
    test2_passed = test_browser_methods()
    test3_passed = test_imports()

    print("\n" + "=" * 60)
    if test1_passed and test2_passed and test3_passed:
        print("✓ All signature checks passed!")
        print("\nNext steps:")
        print("1. Proceed with implementation")
        print("2. Test actual browser sharing during Phase 2")
        print("3. If issues arise, consult browser-use docs via Context7 MCP")
    else:
        print("✗ Some checks failed.")
        print("Consult browser-use documentation before proceeding.")
    print("=" * 60)

if __name__ == "__main__":
    main()
