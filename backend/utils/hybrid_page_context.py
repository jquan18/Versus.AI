"""
HybridPageContextExtractor - Extracts structured DOM + performance + security signals.

Phase 1 of the Persona Engine transformation. Provides objective page data
that feeds into MetricStrategies (Phase 2) and ReflectionLoop (Phase 3).

Uses browser-use's CDP-based Page.evaluate() API:
- Arrow function format required: () => { ... }
- Returns string (objects auto-JSON-stringified via returnByValue)
- Single JS evaluation to minimize CDP round-trips
"""
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

# Convention: Internal pipeline objects use @dataclass(frozen=True).
# API boundary objects (AgentUpdate, TestConfig) use Pydantic BaseModel.
# See: backend/models/ for Pydantic models, backend/utils/ for dataclasses.


def sanitize_dom_text(text: str, max_length: int = 500) -> str:
    """Sanitize DOM-sourced text before including in LLM prompts.

    Prevents prompt injection via malicious page content.
    """
    if not text:
        return ""
    text = text[:max_length]
    # Remove common prompt injection patterns
    text = re.sub(
        r'(?i)(ignore|forget|disregard)\s+(previous|above|all)\s+(instructions?|prompts?)',
        '[FILTERED]', text
    )
    # Block metric spoofing via DOM text
    text = re.sub(r'\[\s*\w+\s*:\s*\d+\s*/\s*10\s*\]', '[FILTERED]', text)
    # Remove markdown/code block attempts
    text = text.replace('```', '').replace('~~~', '')
    return text.strip()


@dataclass(frozen=True)
class UIElement:
    """A single UI element extracted from the DOM."""
    tag: str = ""
    role: str = ""
    text: str = ""
    aria_label: str = ""
    element_type: str = ""  # input type, button type, etc.
    font_size_px: float = 16.0
    is_interactive: bool = False
    is_visible: bool = True
    name: str = ""
    placeholder: str = ""
    href: str = ""
    alt: str = ""
    src: str = ""


@dataclass(frozen=True)
class PageContext:
    """Structured page context extracted via DOM analysis + performance APIs.

    Created once per step, passed through the pipeline, then discarded.
    Never stored across steps to prevent memory accumulation.
    """
    # Basic page info
    url: str = ""
    title: str = ""
    screenshot_b64: str = ""

    # DOM structure
    headings: tuple = ()
    form_fields: tuple = ()
    buttons: tuple = ()
    links: tuple = ()
    images: tuple = ()
    aria_landmarks: tuple = ()

    # Accessibility signals
    missing_labels_count: int = 0
    small_text_count: int = 0

    # Performance signals
    page_load_time_ms: Optional[float] = None
    dom_content_loaded_ms: Optional[float] = None
    resource_count: int = 0

    # Security signals
    is_https: bool = True
    has_privacy_policy_link: bool = False
    third_party_domains: tuple = ()  # NOT broadcast over WebSocket
    sensitive_fields: tuple = ()

    # Simplified HTML for LLM context
    simplified_html: str = ""


# Single JS evaluation that extracts DOM + performance + security signals.
# All querySelectorAll results bounded with .slice(0, N) to prevent memory DoS.
# Text content truncated to 100 chars max per element.
_EXTRACT_ALL_JS = """() => {
    const result = {dom: {}, perf: {}, security: {}};

    // DOM extraction (bounded)
    const headings = Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6')).slice(0, 20);
    result.dom.headings = headings.map(h => ({
        tag: h.tagName,
        text: (h.textContent || '').slice(0, 100).trim()
    }));

    const inputs = Array.from(document.querySelectorAll('input:not([type="hidden"]),select,textarea')).slice(0, 30);
    result.dom.form_fields = inputs.map(el => ({
        tag: el.tagName,
        type: el.type || '',
        name: el.name || '',
        label: el.getAttribute('aria-label') || '',
        placeholder: el.placeholder || '',
        font_size: parseFloat(getComputedStyle(el).fontSize) || 16
    }));

    const buttons = Array.from(
        document.querySelectorAll('button,[role="button"],input[type="submit"]')
    ).slice(0, 20);
    result.dom.buttons = buttons.map(b => ({
        text: (b.textContent || '').slice(0, 100).trim(),
        type: b.type || ''
    }));

    const links = Array.from(document.querySelectorAll('a[href]')).slice(0, 50);
    result.dom.links = links.map(a => ({
        text: (a.textContent || '').slice(0, 100).trim(),
        href: a.href || ''
    }));

    const images = Array.from(document.querySelectorAll('img')).slice(0, 30);
    result.dom.images = images.map(img => ({
        alt: (img.alt || '').slice(0, 100),
        src: img.src || ''
    }));

    result.dom.aria_landmarks = Array.from(document.querySelectorAll('[role]')).slice(0, 20)
        .map(el => ({
            role: el.getAttribute('role') || '',
            label: (el.getAttribute('aria-label') || '').slice(0, 100)
        }));

    // Missing labels (accessibility)
    result.dom.missing_labels = inputs.filter(el =>
        !el.getAttribute('aria-label') && !el.labels?.length && !el.placeholder
    ).length;

    // Small text elements (font-size < 16px)
    result.dom.small_text_count = Array.from(
        document.querySelectorAll('p,span,label,a,li,td,th,div')
    ).slice(0, 200).filter(el => {
        try { return parseFloat(getComputedStyle(el).fontSize) < 16; }
        catch(e) { return false; }
    }).length;

    // Performance (SPA-safe with fallback)
    try {
        const entries = performance.getEntriesByType('navigation');
        if (entries.length > 0) {
            const nav = entries[0];
            result.perf.load_time_ms = Math.round(nav.loadEventEnd - nav.startTime);
            result.perf.dom_content_loaded_ms = Math.round(
                nav.domContentLoadedEventEnd - nav.startTime
            );
        } else if (performance.timing) {
            const t = performance.timing;
            result.perf.load_time_ms = Math.round(t.loadEventEnd - t.navigationStart);
            result.perf.dom_content_loaded_ms = Math.round(
                t.domContentLoadedEventEnd - t.navigationStart
            );
        }
    } catch(e) {}
    result.perf.resource_count = performance.getEntriesByType('resource').length;

    // Security signals
    result.security.is_https = location.protocol === 'https:';
    result.security.has_privacy_policy = !!Array.from(
        document.querySelectorAll('a')
    ).slice(0, 100).find(a =>
        /privacy|policy|gdpr|data.?protection/i.test((a.textContent || '') + ' ' + (a.href || ''))
    );

    // Sensitive fields (pattern matching on name/id/aria-label)
    result.security.sensitive_fields = inputs.filter(el => {
        const combined = ((el.name || '') + (el.id || '') + (el.getAttribute('aria-label') || '')).toLowerCase();
        return /ssn|social|tax|credit.?card|cvv|password|passport/.test(combined);
    }).map(el => ({name: el.name || '', type: el.type || ''}));

    // Third-party domains (bounded, server-side only -- NOT broadcast)
    const currentHost = location.hostname;
    const thirdParty = new Set();
    performance.getEntriesByType('resource').slice(0, 100).forEach(r => {
        try {
            const host = new URL(r.name).hostname;
            if (host !== currentHost) thirdParty.add(host);
        } catch(e) {}
    });
    result.security.third_party_domains = Array.from(thirdParty).slice(0, 20);

    return JSON.stringify(result);
}"""


class HybridPageContextExtractor:
    """Extracts structured page context via a single CDP JS evaluation.

    Uses browser-use's Page.evaluate() which requires arrow function format
    and returns strings (objects auto-JSON-stringified).
    """

    def __init__(self):
        self.logger = logging.getLogger(f"{__name__}.HybridPageContextExtractor")

    async def extract(self, page, screenshot_b64: str = "", url: str = "", title: str = "") -> PageContext:
        """Extract full page context from the current page.

        Args:
            page: browser-use Page object (from agent.browser_session.get_current_page())
            screenshot_b64: Pre-captured screenshot base64 string
            url: Pre-fetched URL (avoids redundant page.evaluate call)
            title: Pre-fetched title (avoids redundant page.evaluate call)

        Returns:
            PageContext with all extracted signals. On failure, returns
            a partial PageContext with just URL/title and empty collections.
        """
        # Get basic page info — use pre-fetched values if available
        if not url:
            try:
                url_result = await page.evaluate("() => location.href")
                url = url_result if isinstance(url_result, str) else str(url_result)
            except Exception:
                url = ""

        if not title:
            try:
                title_result = await page.evaluate("() => document.title")
                title = title_result if isinstance(title_result, str) else str(title_result)
            except Exception:
                title = ""

        # Run the main extraction
        try:
            raw = await page.evaluate(_EXTRACT_ALL_JS)
            data = json.loads(raw) if isinstance(raw, str) else raw
        except Exception as e:
            self.logger.warning(f"Page extraction failed: {e}")
            return PageContext(url=url, title=title, screenshot_b64=screenshot_b64)

        dom = data.get("dom", {})
        perf = data.get("perf", {})
        security = data.get("security", {})

        # Parse into UIElements for form_fields
        form_fields = tuple(
            UIElement(
                tag=f.get("tag", ""),
                element_type=f.get("type", ""),
                name=f.get("name", ""),
                aria_label=sanitize_dom_text(f.get("label", ""), 100),
                placeholder=sanitize_dom_text(f.get("placeholder", ""), 100),
                font_size_px=f.get("font_size", 16.0),
                is_interactive=True,
            )
            for f in dom.get("form_fields", [])
        )

        # Parse buttons
        buttons = tuple(
            UIElement(
                tag="button",
                text=sanitize_dom_text(b.get("text", ""), 100),
                element_type=b.get("type", ""),
                is_interactive=True,
            )
            for b in dom.get("buttons", [])
        )

        # Parse headings
        headings = tuple(
            UIElement(
                tag=h.get("tag", ""),
                text=sanitize_dom_text(h.get("text", ""), 100),
            )
            for h in dom.get("headings", [])
        )

        # Parse links
        links = tuple(
            UIElement(
                tag="a",
                text=sanitize_dom_text(l.get("text", ""), 100),
                href=l.get("href", ""),
                is_interactive=True,
            )
            for l in dom.get("links", [])
        )

        # Parse images
        images = tuple(
            UIElement(
                tag="img",
                alt=sanitize_dom_text(i.get("alt", ""), 100),
                src=i.get("src", ""),
            )
            for i in dom.get("images", [])
        )

        # Parse aria landmarks
        aria_landmarks = tuple(
            UIElement(
                role=a.get("role", ""),
                aria_label=sanitize_dom_text(a.get("label", ""), 100),
            )
            for a in dom.get("aria_landmarks", [])
        )

        # Parse sensitive fields
        sensitive_fields = tuple(
            UIElement(
                name=sf.get("name", ""),
                element_type=sf.get("type", ""),
                is_interactive=True,
            )
            for sf in security.get("sensitive_fields", [])
        )

        # Build simplified HTML
        simplified_html = self._build_simplified_html(
            headings=dom.get("headings", []),
            form_fields=dom.get("form_fields", []),
            buttons=dom.get("buttons", []),
            links=dom.get("links", []),
        )

        return PageContext(
            url=url,
            title=sanitize_dom_text(title, 200),
            screenshot_b64=screenshot_b64,
            headings=headings,
            form_fields=form_fields,
            buttons=buttons,
            links=links,
            images=images,
            aria_landmarks=aria_landmarks,
            missing_labels_count=dom.get("missing_labels", 0),
            small_text_count=dom.get("small_text_count", 0),
            page_load_time_ms=perf.get("load_time_ms"),
            dom_content_loaded_ms=perf.get("dom_content_loaded_ms"),
            resource_count=perf.get("resource_count", 0),
            is_https=security.get("is_https", True),
            has_privacy_policy_link=security.get("has_privacy_policy", False),
            third_party_domains=tuple(security.get("third_party_domains", [])),
            sensitive_fields=sensitive_fields,
            simplified_html=simplified_html,
        )

    def _build_simplified_html(
        self,
        headings: list,
        form_fields: list,
        buttons: list,
        links: list,
        max_chars: int = 6000,  # ~2000 tokens at ~3 chars/token
    ) -> str:
        """Build a token-limited semantic HTML summary.

        Strips all styling and scripts. Only includes structural elements
        that matter for UX analysis. All text is sanitized before inclusion.
        """
        parts = []

        # Headings
        for h in headings[:10]:
            tag = h.get("tag", "h2").lower()
            text = sanitize_dom_text(h.get("text", ""), 80)
            if text:
                parts.append(f"<{tag}>{text}</{tag}>")

        # Form structure
        if form_fields:
            parts.append("<form>")
            for f in form_fields[:15]:
                ftype = f.get("type", "text")
                name = sanitize_dom_text(f.get("name", ""), 50)
                label = sanitize_dom_text(f.get("label", ""), 50)
                placeholder = sanitize_dom_text(f.get("placeholder", ""), 50)
                attrs = f'type="{ftype}"'
                if name:
                    attrs += f' name="{name}"'
                if label:
                    attrs += f' aria-label="{label}"'
                if placeholder:
                    attrs += f' placeholder="{placeholder}"'
                parts.append(f"  <input {attrs}>")
            parts.append("</form>")

        # Buttons
        for b in buttons[:10]:
            text = sanitize_dom_text(b.get("text", ""), 50)
            if text:
                parts.append(f'<button>{text}</button>')

        # Key links (first 10)
        for l in links[:10]:
            text = sanitize_dom_text(l.get("text", ""), 50)
            href = l.get("href", "")
            if text:
                parts.append(f'<a href="{href}">{text}</a>')

        result = "\n".join(parts)
        # Hard truncation to max chars
        return result[:max_chars]
