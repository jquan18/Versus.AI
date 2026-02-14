"""Captures rich CDP evidence when a UX issue is detected during persona run."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Optional

from backend.models.issue_evidence import (
    CSSRuleMatch, IssueCategory, IssueEvidence,
)

logger = logging.getLogger(__name__)

# Keyword -> category mapping for classification
_CATEGORY_KEYWORDS: list[tuple[list[str], IssueCategory]] = [
    (["font-size", "font size", "text size", "color contrast", "colour", "spacing",
      "margin", "padding", "border", "background", "opacity", "z-index",
      "overflow", "visibility", "display: none"], IssueCategory.CSS_STYLING),
    (["accessible", "accessibility", "aria", "wcag", "screen reader", "alt text",
      "keyboard", "tab order", "focus"], IssueCategory.ACCESSIBILITY),
    (["responsive", "mobile", "viewport", "breakpoint", "media query",
      "touch target", "tap target", "orientation"], IssueCategory.LAYOUT_RESPONSIVE),
    (["500", "502", "503", "504", "server error", "internal error",
      "gateway", "timeout"], IssueCategory.SERVER_ERROR),
    (["slow", "load time", "performance", "lcp", "fid", "cls",
      "render", "blocking", "bundle"], IssueCategory.PERFORMANCE),
    (["404", "not found", "navigation", "route", "redirect", "back button",
      "deep link", "breadcrumb"], IssueCategory.NAVIGATION),
    (["form", "validation", "required", "input", "submit", "error message",
      "field"], IssueCategory.FORM_VALIDATION),
    (["animation", "transition", "keyframe", "jank", "stutter",
      "flash"], IssueCategory.ANIMATION),
    (["font", "typeface", "foit", "fout", "font-display", "web font",
      "typography", "line-height", "letter-spacing"], IssueCategory.TYPOGRAPHY),
    (["image", "img", "broken image", "alt", "srcset", "video", "media",
      "lazy load"], IssueCategory.IMAGE_MEDIA),
    (["third-party", "analytics", "tracking", "gtm", "cookie consent",
      "widget", "chat widget"], IssueCategory.THIRD_PARTY),
    (["localstorage", "sessionstorage", "indexeddb", "cache", "persist",
      "storage"], IssueCategory.STATE_PERSISTENCE),
    (["security", "http:", "insecure", "xss", "csrf", "token exposed",
      "password"], IssueCategory.SECURITY),
    (["translation", "i18n", "locale", "rtl", "language",
      "internationalization"], IssueCategory.I18N),
    (["meta", "seo", "title tag", "description", "og:", "structured data",
      "canonical"], IssueCategory.SEO),
    (["dark mode", "theme", "color-scheme", "prefers-color-scheme",
      "light mode"], IssueCategory.DARK_MODE),
    (["placeholder", "lorem ipsum", "todo", "empty state",
      "truncat"], IssueCategory.CONTENT_COPY),
    (["crash", "white screen", "error boundary", "unhandled",
      "uncaught"], IssueCategory.ERROR_BOUNDARY),
    (["websocket", "real-time", "realtime", "socket", "sse",
      "event source"], IssueCategory.WEBSOCKET),
    (["hover", "focus indicator", "loading spinner", "skeleton",
      "feedback", "click.*no response"], IssueCategory.MICRO_INTERACTION),
    (["null", "undefined", "typeerror", "referenceerror",
      "cannot read prop"], IssueCategory.BUSINESS_LOGIC),
    (["api", "endpoint", "cors", "401", "403", "fetch failed",
      "network error"], IssueCategory.API_NETWORK),
    (["festival", "holiday", "seasonal", "campaign", "promotion",
      "banner"], IssueCategory.MARKETING),
    (["print", "@media print", "page break"], IssueCategory.PRINT),
    (["cross-browser", "safari", "firefox", "vendor prefix",
      "webkit"], IssueCategory.CROSS_BROWSER),
]


class CDPEvidenceCollector:
    """Collects rich evidence from the browser via CDP when an issue is detected."""

    def __init__(self, page: Any):
        self._page = page

    async def collect_element_evidence(
        self,
        issue_text: str,
        element_selector: str,
        page_url: str,
        step_number: int,
        screenshot_b64: str = "",
    ) -> IssueEvidence:
        """Collect full CDP evidence for a detected issue."""
        # 1. Gather element info via page.evaluate (works with browser-use CDP)
        element_data = await self._collect_element_data(element_selector)

        # 2. Try to collect CSS rules via CDP client (may not be available)
        css_rules: list[CSSRuleMatch] = []
        try:
            client = getattr(self._page, "_client", None)
            session_id = getattr(self._page, "session_id", None)
            if client and session_id:
                css_rules = await self._collect_css_rules(
                    element_selector, client, session_id
                )
        except Exception as e:
            logger.warning("CDP CSS collection failed (non-fatal): %s", e)

        # 3. Classify the issue category
        category = self._classify_issue(issue_text)

        return IssueEvidence(
            issue_text=issue_text,
            issue_category=category,
            element_selector=element_data.get("selector", element_selector),
            element_classes=element_data.get("classes", []),
            element_id=element_data.get("id"),
            element_tag=element_data.get("tag", "unknown"),
            element_text=element_data.get("text", "")[:200],
            element_dom_path=element_data.get("domPath", ""),
            element_attributes=element_data.get("attributes", {}),
            element_bounding_box=element_data.get("boundingBox", {}),
            computed_styles=element_data.get("computedStyles", {}),
            matched_css_rules=css_rules,
            framework=element_data.get("framework"),
            component_name=element_data.get("componentName"),
            page_url=page_url,
            viewport=await self._get_viewport(),
            screenshot_b64=screenshot_b64,
            step_number=step_number,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    async def _collect_element_data(self, selector: str) -> dict:
        """Use page.evaluate to extract element metadata."""
        try:
            return await self._page.evaluate("""(sel) => {
                const el = document.querySelector(sel);
                if (!el) return {};

                const classes = Array.from(el.classList);

                const path = [];
                let node = el;
                while (node && node !== document.documentElement) {
                    let s = node.tagName.toLowerCase();
                    if (node.id) s += '#' + node.id;
                    else if (node.classList.length) s += '.' + Array.from(node.classList).join('.');
                    path.unshift(s);
                    node = node.parentElement;
                }
                path.unshift('html');

                const attrs = {};
                for (const a of el.attributes) {
                    if (['class', 'id', 'style'].includes(a.name)) continue;
                    attrs[a.name] = a.value;
                }

                const cs = window.getComputedStyle(el);
                const styleProps = [
                    'font-size', 'font-family', 'font-weight', 'color',
                    'background-color', 'width', 'height', 'padding',
                    'margin', 'display', 'visibility', 'opacity',
                    'position', 'z-index', 'overflow', 'cursor',
                    'pointer-events', 'touch-action', 'min-height',
                    'min-width', 'line-height', 'letter-spacing',
                    'text-overflow', 'border', 'border-radius',
                    'box-shadow', 'transition', 'animation',
                ];
                const computedStyles = {};
                for (const p of styleProps) {
                    const v = cs.getPropertyValue(p);
                    if (v && v !== 'none' && v !== 'normal' && v !== 'auto' && v !== '0px')
                        computedStyles[p] = v;
                }

                const rect = el.getBoundingClientRect();
                const boundingBox = {
                    x: Math.round(rect.x), y: Math.round(rect.y),
                    width: Math.round(rect.width), height: Math.round(rect.height),
                };

                let framework = null;
                let componentName = null;
                const fiberKey = Object.keys(el).find(k => k.startsWith('__reactFiber$'));
                if (fiberKey) {
                    framework = 'react';
                    let fiber = el[fiberKey];
                    while (fiber) {
                        if (fiber.type && typeof fiber.type === 'function') {
                            componentName = fiber.type.displayName || fiber.type.name || null;
                            break;
                        }
                        fiber = fiber.return;
                    }
                }
                if (!framework && el.__vue__) framework = 'vue';
                if (!framework && el.getAttribute('ng-version')) framework = 'angular';

                return {
                    selector: sel, classes, id: el.id || null,
                    tag: el.tagName,
                    text: (el.textContent || '').trim().substring(0, 200),
                    domPath: path.join(' > '),
                    attributes: attrs, boundingBox, computedStyles,
                    framework, componentName,
                };
            }""", selector)
        except Exception as e:
            logger.warning("Element data collection failed: %s", e)
            return {"selector": selector}

    async def _collect_css_rules(
        self, selector: str, client: Any, session_id: str
    ) -> list[CSSRuleMatch]:
        """Use CDP CSS domain to get matched CSS rules with source locations."""
        rules: list[CSSRuleMatch] = []
        try:
            doc = await client.send_raw(
                "DOM.getDocument", {}, session_id=session_id
            )
            node = await client.send_raw(
                "DOM.querySelector",
                {"nodeId": doc["root"]["nodeId"], "selector": selector},
                session_id=session_id,
            )
            if not node.get("nodeId"):
                return rules

            matched = await client.send_raw(
                "CSS.getMatchedStylesForNode",
                {"nodeId": node["nodeId"]},
                session_id=session_id,
            )

            stylesheet_cache: dict[str, str] = {}

            for entry in matched.get("matchedCSSRules", []):
                rule = entry.get("rule", {})
                style = rule.get("style", {})
                sheet_id = style.get("styleSheetId")
                origin = rule.get("origin", "")

                if origin == "user-agent":
                    continue

                selector_text = ""
                sel_list = rule.get("selectorList", {})
                if sel_list.get("selectors"):
                    selector_text = sel_list["selectors"][0].get("text", "")

                source_url = stylesheet_cache.get(sheet_id)
                if sheet_id and sheet_id not in stylesheet_cache:
                    try:
                        sheet = await client.send_raw(
                            "CSS.getStyleSheetText",
                            {"styleSheetId": sheet_id},
                            session_id=session_id,
                        )
                        source_url = sheet.get("sourceURL", "")
                        stylesheet_cache[sheet_id] = source_url
                    except Exception:
                        stylesheet_cache[sheet_id] = ""

                for prop in style.get("cssProperties", []):
                    prop_range = prop.get("range", {})
                    rules.append(CSSRuleMatch(
                        selector=selector_text,
                        property_name=prop["name"],
                        property_value=prop["value"],
                        stylesheet_url=source_url or None,
                        source_line=prop_range.get("startLine"),
                        source_column=prop_range.get("startColumn"),
                        is_inline=(origin == "inline"),
                    ))

        except Exception as e:
            logger.warning("CSS rule collection failed: %s", e)

        return rules

    async def _get_viewport(self) -> dict[str, int]:
        try:
            return await self._page.evaluate("""() => ({
                width: window.innerWidth, height: window.innerHeight
            })""")
        except Exception:
            return {"width": 0, "height": 0}

    def _classify_issue(self, issue_text: str) -> IssueCategory:
        """Classify issue text into a category using keyword matching."""
        text_lower = issue_text.lower()
        for keywords, category in _CATEGORY_KEYWORDS:
            for keyword in keywords:
                if keyword in text_lower:
                    return category
        return IssueCategory.UNKNOWN
