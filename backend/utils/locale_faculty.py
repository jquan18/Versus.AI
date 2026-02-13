"""
Locale Auditor - Mental faculty for multi-language testing.

Detects i18n/l10n issues when testing in non-English locales:
- Mixed-language content (e.g., English strings on a Chinese page)
- RTL layout issues for Arabic/Hebrew
- Untranslated strings, date/currency format mismatches
- Text overflow from long translations
"""
import re
import logging
from typing import Dict, Any

from backend.utils.mental_faculties import StepContext

logger = logging.getLogger(__name__)

# Locale metadata for detection rules
LOCALE_CONFIG = {
    "zh-CN": {"name": "Chinese (Simplified)", "rtl": False, "script_pattern": r"[\u4e00-\u9fff]"},
    "zh-TW": {"name": "Chinese (Traditional)", "rtl": False, "script_pattern": r"[\u4e00-\u9fff]"},
    "ar-SA": {"name": "Arabic", "rtl": True, "script_pattern": r"[\u0600-\u06ff]"},
    "he-IL": {"name": "Hebrew", "rtl": True, "script_pattern": r"[\u0590-\u05ff]"},
    "ja-JP": {"name": "Japanese", "rtl": False, "script_pattern": r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]"},
    "ko-KR": {"name": "Korean", "rtl": False, "script_pattern": r"[\uac00-\ud7af]"},
    "pt-BR": {"name": "Portuguese (Brazil)", "rtl": False, "script_pattern": r"[a-zA-ZÀ-ÿ]"},
    "ms-MY": {"name": "Malay", "rtl": False, "script_pattern": r"[a-zA-Z]"},
    "de-DE": {"name": "German", "rtl": False, "script_pattern": r"[a-zA-ZÄÖÜäöüß]"},
    "fr-FR": {"name": "French", "rtl": False, "script_pattern": r"[a-zA-ZÀ-ÿ]"},
    "es-ES": {"name": "Spanish", "rtl": False, "script_pattern": r"[a-zA-ZÀ-ÿ¡¿ñÑ]"},
}

# Common English UI strings that should be translated
UNTRANSLATED_MARKERS = [
    r"\bSign Up\b", r"\bLog In\b", r"\bSubmit\b", r"\bNext\b",
    r"\bContinue\b", r"\bCreate Account\b", r"\bPassword\b",
    r"\bEmail\b", r"\bPhone\b", r"\bTerms\b", r"\bPrivacy\b",
    r"\bError\b", r"\bRequired\b", r"\bInvalid\b",
]


class LocaleAuditor:
    """Mental faculty that audits locale-specific UX issues.

    Only active when locale != 'en-US'. Checks for:
    - Untranslated English strings in non-English locale
    - RTL layout issues (direction: rtl missing)
    - Mixed-language content
    """

    def __init__(self, locale: str):
        self.locale = locale
        self.config = LOCALE_CONFIG.get(locale, {})
        self.is_rtl = self.config.get("rtl", False)
        self.locale_name = self.config.get("name", locale)

    def process(self, context: StepContext, state: Dict[str, Any]) -> None:
        """Check for locale-specific issues in current step.

        Reads: context.thought, context.page_context
        Writes: state["pending_issues"]
        """
        if not context.page_context:
            return

        pending = state.setdefault("pending_issues", [])
        locale_issues = state.setdefault("locale_issues_found", set())

        # Check page text for untranslated English strings
        page_text = ""
        if hasattr(context.page_context, "buttons"):
            page_text += " ".join(
                b.get("text", "") for b in context.page_context.buttons if isinstance(b, dict)
            )
        if hasattr(context.page_context, "form_fields"):
            page_text += " ".join(
                f.get("label", "") + " " + f.get("placeholder", "")
                for f in context.page_context.form_fields if isinstance(f, dict)
            )

        if page_text:
            for marker in UNTRANSLATED_MARKERS:
                if re.search(marker, page_text, re.IGNORECASE):
                    key = f"untranslated:{marker}"
                    if key not in locale_issues:
                        locale_issues.add(key)
                        match = re.search(marker, page_text, re.IGNORECASE)
                        pending.append(
                            f"[i18n] Untranslated text '{match.group()}' found on "
                            f"{self.locale_name} ({self.locale}) page at {context.url}"
                        )

        # Check for RTL issues (Arabic/Hebrew)
        if self.is_rtl:
            thought_lower = (context.thought or "").lower()
            rtl_issue_phrases = [
                "text overlapping", "misaligned", "reversed",
                "wrong direction", "left-to-right", "cut off",
                "overflow", "truncated",
            ]
            for phrase in rtl_issue_phrases:
                if phrase in thought_lower:
                    key = f"rtl:{phrase}"
                    if key not in locale_issues:
                        locale_issues.add(key)
                        pending.append(
                            f"[i18n] RTL layout issue ({phrase}) detected on "
                            f"{self.locale_name} page at {context.url}"
                        )
                    break  # One RTL issue per step max

        # Check agent thought for locale observations
        if context.thought:
            thought_lower = context.thought.lower()
            locale_flags = [
                "not translated", "in english", "wrong language",
                "mixed language", "date format", "currency format",
                "wrong format",
            ]
            for flag in locale_flags:
                if flag in thought_lower:
                    key = f"locale_obs:{flag}"
                    if key not in locale_issues:
                        locale_issues.add(key)
                        pending.append(
                            f"[i18n] Agent observed '{flag}' on {self.locale_name} "
                            f"({self.locale}) page at {context.url}"
                        )
                    break
