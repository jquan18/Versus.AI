"""
Turnstile Token Injector — Injects CapSolver-obtained tokens into Cloudflare
Turnstile widgets running in the browser-use controlled browser.

This is the KEY approach that actually works:
1. CapSolver solves the Turnstile challenge server-side and returns a token
2. We inject that token into the Turnstile widget on the SAME page
3. Cloudflare validates the token, sets cf_clearance cookies in THIS browser
4. The page auto-submits and redirects to the real content

Unlike cookie transfer (which fails because Cloudflare validates browser
fingerprint), this works because the token validation + cookie setting
happens in the SAME browser session.
"""
import asyncio
import json
import logging
import time
from typing import Optional, Tuple

logger = logging.getLogger(__name__)


# JavaScript to extract Turnstile sitekey from the page
JS_EXTRACT_SITEKEY = r"""
() => {
    // Method 1: Look for data-sitekey on Turnstile container
    const turnstileEl = document.querySelector('[data-sitekey]')
        || document.querySelector('.cf-turnstile[data-sitekey]');
    if (turnstileEl) {
        return { sitekey: turnstileEl.getAttribute('data-sitekey'), method: 'data-sitekey' };
    }

    // Method 2: Look in _cf_chl_opt (Cloudflare challenge options)
    if (window._cf_chl_opt && window._cf_chl_opt.cTurnstileKey) {
        return { sitekey: window._cf_chl_opt.cTurnstileKey, method: '_cf_chl_opt' };
    }

    // Method 3: Search all scripts for turnstile sitekey patterns
    const scripts = document.querySelectorAll('script');
    for (const script of scripts) {
        const text = script.textContent || script.innerText || '';
        // Look for sitekey in turnstile.render() calls
        const renderMatch = text.match(/turnstile\\.render\\([^)]*sitekey['"\\s:]+['"]([0-9a-zA-Z_-]+)['"]/);
        if (renderMatch) return { sitekey: renderMatch[1], method: 'render_call' };

        // Look for cTurnstileKey in CF options
        const cfMatch = text.match(/cTurnstileKey['"\\s:]+['"]([0-9a-zA-Z_-]+)['"]/);
        if (cfMatch) return { sitekey: cfMatch[1], method: 'cf_options' };

        // Look for sitekey in any CF config
        const sitekeyMatch = text.match(/['"]sitekey['"]\\s*:\\s*['"]([0-9a-zA-Z_-]{20,})['"]/);
        if (sitekeyMatch) return { sitekey: sitekeyMatch[1], method: 'script_config' };
    }

    // Method 4: Check ALL iframes for Cloudflare challenge sitekey
    const allIframes = document.querySelectorAll('iframe');
    for (const iframe of allIframes) {
        const src = iframe.getAttribute('src') || '';
        if (src.includes('challenges.cloudflare.com') || src.includes('turnstile')) {
            const keyMatch = src.match(/[?&]k=([^&]+)/);
            if (keyMatch) return { sitekey: keyMatch[1], method: 'iframe_src' };
        }
    }

    // Method 5: Look for turnstile response input (sitekey might be nearby)
    const responseInput = document.querySelector('input[name="cf-turnstile-response"]');
    if (responseInput) {
        const parent = responseInput.closest('[data-sitekey]');
        if (parent) return { sitekey: parent.getAttribute('data-sitekey'), method: 'response_input_parent' };
    }

    // Method 6: Check shadow DOMs of custom elements (Turnstile widget renders in shadow DOM)
    const cfWidgets = document.querySelectorAll('[id^="cf-chl-widget"]');
    for (const widget of cfWidgets) {
        // Check the widget's children for iframes
        const innerIframe = widget.querySelector('iframe');
        if (innerIframe) {
            const src = innerIframe.getAttribute('src') || '';
            const keyMatch = src.match(/[?&]k=([^&]+)/);
            if (keyMatch) return { sitekey: keyMatch[1], method: 'widget_iframe' };
        }
        // Check data attributes
        const sk = widget.getAttribute('data-sitekey');
        if (sk) return { sitekey: sk, method: 'widget_data_attr' };
    }

    // Method 7: Extract from page HTML as last resort (Cloudflare embeds key in script)
    const bodyHtml = document.body ? document.body.innerHTML : '';
    const htmlKeyMatch = bodyHtml.match(/turnstileKey["'\s:]+["']([0-9a-zA-Z_.-]{20,})["']/i);
    if (htmlKeyMatch) return { sitekey: htmlKeyMatch[1], method: 'html_pattern' };

    return null;
}
"""


# JavaScript to inject a Turnstile token and trigger form submission
JS_INJECT_TOKEN = """
(token) => {
    const results = { steps: [], success: false };

    try {
        // Step 1: Set all Turnstile response inputs
        const responseInputs = document.querySelectorAll(
            'input[name="cf-turnstile-response"], ' +
            'textarea[name="cf-turnstile-response"], ' +
            '[name="cf-turnstile-response"]'
        );
        responseInputs.forEach(el => {
            el.value = token;
            results.steps.push('set_response_input: ' + el.tagName);
        });

        // Step 2: Try to call the Turnstile callback directly
        // Cloudflare stores callbacks in various places
        if (window.turnstile) {
            // If turnstile API is available, try to trigger via widget
            const widgets = document.querySelectorAll('.cf-turnstile, [data-turnstile-callback]');
            widgets.forEach(w => {
                const callbackName = w.getAttribute('data-callback') || w.getAttribute('data-turnstile-callback');
                if (callbackName && window[callbackName]) {
                    window[callbackName](token);
                    results.steps.push('called_callback: ' + callbackName);
                }
            });
        }

        // Step 3: Look for challenge callback in CF options
        if (window._cf_chl_opt && window._cf_chl_opt.cTurnstileCallback) {
            const cbName = window._cf_chl_opt.cTurnstileCallback;
            if (window[cbName]) {
                window[cbName](token);
                results.steps.push('called_cf_callback: ' + cbName);
            }
        }

        // Step 4: Search for any turnstile callback function
        const callbackPatterns = [
            'onTurnstileSuccess', 'turnstileCallback', 'cfCallback',
            'onCfChallenge', 'challengeCallback'
        ];
        for (const pattern of callbackPatterns) {
            if (window[pattern] && typeof window[pattern] === 'function') {
                window[pattern](token);
                results.steps.push('called_known_callback: ' + pattern);
            }
        }

        // Step 5: Dispatch events that Turnstile listens for
        const turnstileContainers = document.querySelectorAll('.cf-turnstile, [data-sitekey]');
        turnstileContainers.forEach(container => {
            container.dispatchEvent(new CustomEvent('turnstile:success', { detail: { token } }));
            results.steps.push('dispatched_event: turnstile:success');
        });

        // Step 6: Submit the challenge form if it exists
        // On Cloudflare interstitial pages, there's usually a form that auto-submits
        const challengeForm = document.querySelector(
            'form[action*="challenge"], form#challenge-form, ' +
            'form[action*="cdn-cgi"], form[data-challenge]'
        );
        if (challengeForm) {
            // Inject token into the form
            let tokenField = challengeForm.querySelector('[name="cf-turnstile-response"]');
            if (!tokenField) {
                tokenField = document.createElement('input');
                tokenField.type = 'hidden';
                tokenField.name = 'cf-turnstile-response';
                challengeForm.appendChild(tokenField);
            }
            tokenField.value = token;
            challengeForm.submit();
            results.steps.push('submitted_challenge_form');
            results.success = true;
        }

        // Step 7: If no challenge form, try submitting any form with turnstile
        if (!results.success) {
            const forms = document.querySelectorAll('form');
            for (const form of forms) {
                if (form.querySelector('[name="cf-turnstile-response"]')) {
                    form.submit();
                    results.steps.push('submitted_form_with_turnstile');
                    results.success = true;
                    break;
                }
            }
        }

        // Step 8: If still no form, the callback might handle everything
        if (!results.success && results.steps.length > 1) {
            results.success = true;
            results.steps.push('callback_only_no_form');
        }

    } catch (e) {
        results.error = e.message;
        results.steps.push('error: ' + e.message);
    }

    return results;
}
"""


# JavaScript to check if we're still on a Cloudflare challenge page
# IMPORTANT: Must be strict to avoid false positives on normal pages
# that include Cloudflare scripts (e.g. challenge-platform in CDN URLs).
JS_CHECK_CF_CHALLENGE = """
() => {
    const title = (document.title || '').toLowerCase();
    const bodyText = (document.body ? document.body.innerText : '').toLowerCase();

    // Strong signals: these appear only on actual CF challenge pages
    const titleIsChallenge = title.includes('just a moment') ||
        title.includes('attention required') ||
        title.includes('security check') ||
        title === '';

    // Check visible text for challenge page indicators
    const textMarkers = [
        'just a moment', 'checking your browser',
        'performing security verification', 'verify you are human',
        'this process is automatic'
    ];
    const hasTextMarker = textMarkers.some(m => bodyText.includes(m));

    // A real CF challenge page has very little content beyond the challenge
    const bodyLength = (document.body ? document.body.innerText : '').trim().length;
    const isMinimalPage = bodyLength < 500;

    // Check for actual Turnstile widget elements
    const hasTurnstile = !!document.querySelector(
        '.cf-turnstile, [data-sitekey], iframe[src*="challenges.cloudflare.com"]'
    );

    // Check for CF challenge DOM structure (not just script references)
    const hasChallengeDOM = !!document.querySelector(
        '#cf-chl-widget-*, .cf-challenge, #challenge-form, ' +
        '#challenge-running, #challenge-stage, [id*="cf-chl-widget"]'
    );

    // It's a challenge if: (text markers + minimal page) OR (challenge DOM + title hint)
    const isChallenge = (hasTextMarker && (isMinimalPage || hasTurnstile || hasChallengeDOM)) ||
        (hasChallengeDOM && titleIsChallenge);

    return {
        isChallenge,
        title: document.title,
        url: window.location.href,
        hasTurnstile,
        debug: { titleIsChallenge, hasTextMarker, isMinimalPage, hasChallengeDOM, bodyLength }
    };
}
"""


async def extract_turnstile_sitekey(page) -> Optional[dict]:
    """
    Extract the Turnstile sitekey from a live browser page.

    Args:
        page: Playwright Page object or browser-use Page wrapper

    Returns:
        Dict with 'sitekey' and 'method' keys, or None if not found
    """
    try:
        # browser-use Page is CDP-based and has evaluate() directly
        result = await page.evaluate(JS_EXTRACT_SITEKEY)

        # CDP evaluate() may return empty string for JS null
        if not result:
            return None

        # Parse JSON string if needed
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except json.JSONDecodeError:
                logger.debug(f"extract_sitekey: non-JSON result (Turnstile not loaded yet)")
                return None

        if result and isinstance(result, dict) and result.get("sitekey"):
            logger.info(f"Extracted Turnstile sitekey via {result['method']}: {result['sitekey'][:20]}...")
            return result
    except Exception as e:
        logger.debug(f"Failed to extract Turnstile sitekey: {e}")

    return None


async def inject_turnstile_token(page, token: str) -> dict:
    """
    Inject a solved Turnstile token into the page and trigger submission.

    Args:
        page: Playwright Page object or browser-use Page wrapper
        token: The solved Turnstile token from CapSolver

    Returns:
        Dict with injection results (steps taken, success status)
    """
    try:
        # browser-use Page is CDP-based and has evaluate() directly
        result = await page.evaluate(JS_INJECT_TOKEN, token)

        # Parse JSON string if needed
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except json.JSONDecodeError:
                logger.warning(f"Token injection returned non-JSON string: {result[:100]}")
                return {"steps": [], "success": False, "error": "Invalid JSON response"}

        if isinstance(result, dict):
            logger.info(f"Token injection result: {result}")
            return result
        else:
            logger.warning(f"Token injection returned unexpected type: {type(result)}")
            return {"steps": [], "success": False, "error": "Invalid result type"}
    except Exception as e:
        logger.error(f"Token injection failed: {e}")
        return {"steps": [], "success": False, "error": str(e)}


async def is_cloudflare_challenge(page) -> dict:
    """
    Check if the current page is a Cloudflare challenge page.

    Args:
        page: Playwright Page object or browser-use Page wrapper

    Returns:
        Dict with 'isChallenge', 'title', 'url', 'hasTurnstile' keys
    """
    try:
        # browser-use Page is CDP-based and has evaluate() directly
        result = await page.evaluate(JS_CHECK_CF_CHALLENGE)

        # Parse JSON string if needed (browser-use might return string instead of dict)
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except json.JSONDecodeError:
                logger.warning(f"is_cloudflare_challenge got non-JSON string: {result[:100]}")
                return {"isChallenge": False, "title": "", "url": "", "hasTurnstile": False}

        # Ensure result is a dict
        if not isinstance(result, dict):
            logger.warning(f"is_cloudflare_challenge got unexpected type: {type(result)}")
            return {"isChallenge": False, "title": "", "url": "", "hasTurnstile": False}

        return result
    except Exception as e:
        logger.debug(f"CF challenge check failed: {e}")
        return {"isChallenge": False, "title": "", "url": "", "hasTurnstile": False}


async def solve_turnstile_on_page(
    page,
    captcha_solver,
    url: str,
    max_timeout: int = 180,
    max_injection_retries: int = 2,
) -> Tuple[bool, Optional[str]]:
    """
    Full Turnstile solving pipeline for a browser-use page with retry logic.

    1. Check if page is a CF challenge
    2. Extract sitekey
    3. Call CapSolver to solve
    4. Inject token
    5. Wait for page to navigate past challenge
    6. If injection fails, re-extract sitekey and retry with fresh token

    Args:
        page: Playwright Page from browser-use
        captcha_solver: CaptchaSolver instance
        url: Current page URL
        max_timeout: Maximum time to wait for solving
        max_injection_retries: Number of times to retry injection with fresh tokens

    Returns:
        Tuple of (success, error_message)
    """
    start_time = time.time()

    # Step 1: Verify we're on a CF challenge
    cf_check = await is_cloudflare_challenge(page)
    if not cf_check.get("isChallenge"):
        return True, None  # Not a challenge page, nothing to do

    logger.info(f"Cloudflare challenge detected on {url} (hasTurnstile={cf_check.get('hasTurnstile')})")

    # Step 2: Wait for Turnstile widget to initialize.
    # Cloudflare challenge pages load Turnstile dynamically — it can take
    # 5-15 seconds depending on network speed and Cloudflare's JS execution.
    logger.info(f"Waiting for Turnstile to load on {url}...")
    sitekey_info = None
    for wait_attempt in range(8):  # Up to ~24 seconds of waiting
        await asyncio.sleep(3)
        sitekey_info = await extract_turnstile_sitekey(page)
        if sitekey_info:
            logger.info(f"Turnstile sitekey found after {(wait_attempt + 1) * 3}s wait")
            break
        # Also re-check if challenge resolved on its own (e.g. managed challenge auto-passed)
        cf_recheck = await is_cloudflare_challenge(page)
        if not cf_recheck.get("isChallenge"):
            elapsed = time.time() - start_time
            logger.info(f"Cloudflare challenge auto-resolved after {elapsed:.1f}s (no Turnstile needed)")
            return True, None

    last_error = None

    for injection_attempt in range(1 + max_injection_retries):
        if (time.time() - start_time) >= max_timeout:
            break

        attempt_label = f"(attempt {injection_attempt + 1}/{1 + max_injection_retries})"

        # Step 3: Extract sitekey (re-extract on retry as page may have re-rendered)
        if not sitekey_info:
            sitekey_info = await extract_turnstile_sitekey(page)
        if not sitekey_info:
            await asyncio.sleep(5)
            sitekey_info = await extract_turnstile_sitekey(page)

        if not sitekey_info:
            last_error = "Could not extract Turnstile sitekey from page"
            if injection_attempt < max_injection_retries:
                logger.warning(f"Sitekey extraction failed {attempt_label}, retrying in 5s...")
                await asyncio.sleep(5)
                continue
            break

        # Clear for next iteration (will re-extract if needed)
        sitekey_to_use = sitekey_info
        sitekey_info = None

        sitekey = sitekey_to_use["sitekey"]
        logger.info(f"Turnstile sitekey {attempt_label}: {sitekey}")

        # Step 4: Call CapSolver to solve the Turnstile
        from .models import SolveRequest, CaptchaType

        remaining = max(10, int(max_timeout - (time.time() - start_time)))
        response = await captcha_solver.solve(SolveRequest(
            url=url,
            captcha_type=CaptchaType.CLOUDFLARE_TURNSTILE,
            site_key=sitekey,
            max_timeout_seconds=remaining,
        ))

        if not response.success or not response.solution or not response.solution.token:
            error = response.error or "No token returned"
            last_error = f"CapSolver failed: {error}"
            logger.error(f"CapSolver failed to solve Turnstile {attempt_label}: {error}")
            if injection_attempt < max_injection_retries:
                logger.info(f"Requesting fresh token in 3s...")
                await asyncio.sleep(3)
                continue
            break

        token = response.solution.token
        logger.info(f"Got Turnstile token from {response.solution.provider_used.value} ({len(token)} chars) {attempt_label}")

        # Step 5: Inject token into the page
        inject_result = await inject_turnstile_token(page, token)
        logger.info(f"Injection steps {attempt_label}: {inject_result.get('steps', [])}")

        if not inject_result.get("success"):
            logger.warning(f"Token injection reported unsuccessful {attempt_label}, waiting to see if callbacks handled it...")

        # Step 6: Wait for page to navigate past the challenge
        resolved = False
        for i in range(10):  # Max 20 seconds per attempt
            await asyncio.sleep(2)
            cf_check = await is_cloudflare_challenge(page)
            if not cf_check.get("isChallenge"):
                elapsed = time.time() - start_time
                logger.info(f"Cloudflare challenge resolved in {elapsed:.1f}s after token injection {attempt_label}!")
                return True, None

            # Check if URL changed (might have redirected)
            current_url = cf_check.get("url", "")
            if current_url and current_url != url and "challenge" not in current_url.lower():
                elapsed = time.time() - start_time
                logger.info(f"Page redirected to {current_url} after {elapsed:.1f}s {attempt_label}")
                return True, None

            if (time.time() - start_time) >= max_timeout:
                break

        # Injection didn't resolve the challenge — retry with fresh token
        last_error = "Challenge page did not resolve after token injection"
        if injection_attempt < max_injection_retries:
            logger.warning(
                f"Token injection did not resolve challenge {attempt_label}. "
                f"Retrying with fresh token in 3s..."
            )
            await asyncio.sleep(3)

            # Re-check if we're still on a challenge page
            cf_check = await is_cloudflare_challenge(page)
            if not cf_check.get("isChallenge"):
                elapsed = time.time() - start_time
                logger.info(f"Challenge resolved during retry wait after {elapsed:.1f}s")
                return True, None

    return False, last_error or "Challenge page did not resolve after token injection"
