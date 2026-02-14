"""
Fix Generator — LLM-powered code fix generation for detected UX issues.

Takes root causes from the analyzer and produces concrete code patches
(CSS / HTML / JS) that can be applied via GitHub PRs.
"""
import json
import logging
from typing import List, Dict, Optional

from openai import AsyncOpenAI

from backend.config import get_settings
from backend.models import RootCause
from backend.utils.openai_compat import token_limit_kwargs
from backend.models.fix_models import CodeFix, FixProposal


class FixGenerator:
    """Generates code fixes for UX issues using an LLM."""

    def __init__(self):
        settings = get_settings()
        api_key = settings.get_maynor_api_key()
        if not api_key:
            raise ValueError("MAYNOR_API_KEY must be set for fix generation")
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=settings.MAYNOR_BASE_URL + "/v1",
        )
        self.model_name = settings.FIX_GENERATION_MODEL
        self.logger = logging.getLogger(__name__)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate_fixes(
        self,
        root_causes: List[RootCause],
        test_id: str,
        screenshots_map: Optional[Dict[str, str]] = None,
    ) -> List[FixProposal]:
        """Generate fix proposals for a list of root causes.

        Args:
            root_causes: High-priority root causes from the analyzer.
            test_id: Test run identifier.
            screenshots_map: Optional mapping of issue text → base64 screenshot.

        Returns:
            List of FixProposal objects with concrete code changes.
        """
        screenshots_map = screenshots_map or {}
        proposals: List[FixProposal] = []

        for rc in root_causes:
            try:
                screenshot_b64 = screenshots_map.get(rc.root_cause)
                proposal = await self._generate_single_fix(rc, test_id, screenshot_b64)
                if proposal:
                    proposals.append(proposal)
            except Exception as e:
                self.logger.error(f"Fix generation failed for '{rc.root_cause}': {e}", exc_info=True)

        self.logger.info(f"Generated {len(proposals)} fix proposals for test {test_id}")
        return proposals

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _generate_single_fix(
        self,
        root_cause: RootCause,
        test_id: str,
        screenshot_b64: Optional[str] = None,
    ) -> Optional[FixProposal]:
        """Generate a single fix proposal for one root cause."""

        fix_type = await self._classify_fix_type(root_cause)

        if fix_type == "css":
            code_fixes = await self._generate_css_fix(root_cause, screenshot_b64)
        elif fix_type == "html":
            code_fixes = await self._generate_html_fix(root_cause, screenshot_b64)
        elif fix_type == "javascript":
            code_fixes = await self._generate_js_fix(root_cause, screenshot_b64)
        else:
            # multi — combine CSS + HTML
            css_fixes = await self._generate_css_fix(root_cause, screenshot_b64)
            html_fixes = await self._generate_html_fix(root_cause, screenshot_b64)
            code_fixes = css_fixes + html_fixes

        if not code_fixes:
            return None

        verification = self._build_verification_steps(root_cause)

        return FixProposal(
            test_id=test_id,
            issue_id=root_cause.issue_id or "",
            issue_text=root_cause.root_cause,
            severity=root_cause.severity,
            affected_component=root_cause.affected_component,
            code_fixes=code_fixes,
            verification_steps=verification,
        )

    async def _classify_fix_type(self, root_cause: RootCause) -> str:
        """Use the LLM to classify what kind of fix is needed."""
        prompt = (
            "Classify what kind of code fix is needed for this UX issue.\n\n"
            f"ISSUE: {root_cause.root_cause}\n"
            f"COMPONENT: {root_cause.affected_component}\n"
            f"SUGGESTED FIX: {root_cause.suggested_fix}\n\n"
            "Reply with exactly one word: css, html, javascript, or multi"
        )
        try:
            resp = await self.client.chat.completions.create(
                model=self.model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                **token_limit_kwargs(self.model_name, 10),
            )
            answer = resp.choices[0].message.content.strip().lower()
            if answer in ("css", "html", "javascript", "multi"):
                return answer
        except Exception as e:
            self.logger.warning(f"Fix type classification failed: {e}")
        return "css"  # safe default for UX issues

    async def _generate_css_fix(
        self, root_cause: RootCause, screenshot_b64: Optional[str] = None
    ) -> List[CodeFix]:
        return await self._generate_fix_for_language("css", root_cause, screenshot_b64)

    async def _generate_html_fix(
        self, root_cause: RootCause, screenshot_b64: Optional[str] = None
    ) -> List[CodeFix]:
        return await self._generate_fix_for_language("html", root_cause, screenshot_b64)

    async def _generate_js_fix(
        self, root_cause: RootCause, screenshot_b64: Optional[str] = None
    ) -> List[CodeFix]:
        return await self._generate_fix_for_language("javascript", root_cause, screenshot_b64)

    async def _generate_fix_for_language(
        self,
        language: str,
        root_cause: RootCause,
        screenshot_b64: Optional[str] = None,
    ) -> List[CodeFix]:
        """Core fix generation — asks the LLM for a concrete code patch."""

        lang_hints = {
            "css": "Generate a CSS fix. Use realistic selectors based on the component name.",
            "html": "Generate an HTML fix. Show the affected element before and after.",
            "javascript": "Generate a JavaScript fix. Show the function/handler before and after.",
        }

        prompt = (
            "You are a frontend engineer fixing a UX accessibility issue.\n\n"
            f"ISSUE: {root_cause.root_cause}\n"
            f"COMPONENT: {root_cause.affected_component}\n"
            f"SUGGESTED FIX: {root_cause.suggested_fix}\n"
            f"SEVERITY: {root_cause.severity}\n\n"
            f"{lang_hints.get(language, lang_hints['css'])}\n\n"
            "Return ONLY a JSON array (no markdown fences). Each element:\n"
            '{"file_path": "...", "code_before": "...", "code_after": "...", "explanation": "..."}\n\n'
            "Rules:\n"
            "- Follow WCAG 2.1 AA guidelines\n"
            "- Minimal changes only\n"
            "- Use realistic selectors based on the component name\n"
            "- Return 1-3 fixes maximum\n"
        )

        messages: list = [{"role": "user", "content": prompt}]

        # If we have a screenshot, use vision for richer context
        if screenshot_b64:
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{screenshot_b64}"},
                        },
                    ],
                }
            ]

        try:
            resp = await self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                temperature=0.2,
                **token_limit_kwargs(self.model_name, 1500),
            )
            raw = resp.choices[0].message.content.strip()

            # Strip markdown code fences if present
            if raw.startswith("```"):
                raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
            if raw.endswith("```"):
                raw = raw[:-3].rstrip()

            fixes_data = json.loads(raw)
            if isinstance(fixes_data, dict):
                fixes_data = [fixes_data]

            return [
                CodeFix(
                    file_path=f.get("file_path", f"styles/{root_cause.affected_component.lower().replace(' ', '_')}.css"),
                    language=language,
                    code_before=f.get("code_before", ""),
                    code_after=f.get("code_after", ""),
                    explanation=f.get("explanation", ""),
                )
                for f in fixes_data
                if f.get("code_after")
            ]
        except Exception as e:
            self.logger.error(f"LLM fix generation ({language}) failed: {e}", exc_info=True)
            return []

    @staticmethod
    def _build_verification_steps(root_cause: RootCause) -> List[str]:
        steps = list(root_cause.reproduction_steps) if root_cause.reproduction_steps else []
        steps.append("Verify the fix resolves the issue visually")
        steps.append("Run accessibility audit (axe-core / Lighthouse)")
        return steps
