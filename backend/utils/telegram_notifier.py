"""
Telegram Notifier — Rich HTML alerts via Telegram Bot API with team routing.

Sends alerts to team-specific Telegram groups via Bot API:
- Per-issue alerts with severity, team, root cause, screenshot/GIF
- Real-time alerts during test execution (rate-limited per team)
- End-of-test summary with completion rates and root causes
- Test started notification
- Error/failure alerts
- CI pipeline result alerts
"""
import asyncio
import base64
import io
import logging
import os
import time
from typing import Optional, Dict, List

import httpx

from backend.config import get_settings

logger = logging.getLogger(__name__)

# Severity emoji mapping
SEVERITY_EMOJI = {
    "P0": "\u26d4",  # no_entry
    "P1": "\U0001f7e0",  # orange_circle
    "P2": "\U0001f7e1",  # yellow_circle
}

# Emotional state emoji
EMOTION_EMOJI = {
    "calm": "\U0001f642",
    "uneasy": "\U0001f610",
    "frustrated": "\U0001f615",
    "distressed": "\U0001f61f",
    "breaking": "\U0001f621",
}


class TelegramNotifier:
    """Sends alerts via Telegram Bot API with team routing and photo uploads."""

    def __init__(self, websocket_broadcast=None):
        settings = get_settings()
        self.enabled = settings.TELEGRAM_ENABLED
        self.bot_token = settings.TELEGRAM_BOT_TOKEN
        self.default_chat_id = settings.TELEGRAM_DEFAULT_CHAT_ID
        self.websocket_broadcast = websocket_broadcast

        # Team-specific chat IDs
        self.team_chat_ids: Dict[str, str] = {}
        if settings.TELEGRAM_FRONTEND_CHAT_ID:
            self.team_chat_ids["Frontend"] = settings.TELEGRAM_FRONTEND_CHAT_ID
        if settings.TELEGRAM_BACKEND_CHAT_ID:
            self.team_chat_ids["Backend"] = settings.TELEGRAM_BACKEND_CHAT_ID
        if settings.TELEGRAM_UX_CHAT_ID:
            self.team_chat_ids["UX"] = settings.TELEGRAM_UX_CHAT_ID
        if settings.TELEGRAM_INFRA_CHAT_ID:
            self.team_chat_ids["Infrastructure"] = settings.TELEGRAM_INFRA_CHAT_ID
        if settings.TELEGRAM_MOBILE_CHAT_ID:
            self.team_chat_ids["Mobile"] = settings.TELEGRAM_MOBILE_CHAT_ID

        # Rate limiting (per-team, 10s cooldown)
        self._last_sent: Dict[str, float] = {}
        self._rate_limit_seconds = 10

        self._base_url = f"https://api.telegram.org/bot{self.bot_token}"
        self._client = httpx.AsyncClient(timeout=15.0)

    # ── Core transport ──

    async def _send_message(self, chat_id: str, text: str, parse_mode: str = "HTML") -> bool:
        """Send a text message via Telegram Bot API."""
        if not chat_id:
            logger.debug("No chat_id configured, skipping Telegram alert")
            return False

        for attempt in range(2):
            try:
                resp = await self._client.post(
                    f"{self._base_url}/sendMessage",
                    json={
                        "chat_id": chat_id,
                        "text": text,
                        "parse_mode": parse_mode,
                        "disable_web_page_preview": True,
                    },
                )
                data = resp.json()
                if data.get("ok"):
                    return True
                logger.warning(f"Telegram sendMessage error: {data.get('description', resp.text)}")
            except Exception as e:
                logger.warning(f"Telegram sendMessage error (attempt {attempt + 1}): {e}")
                if attempt == 0:
                    await asyncio.sleep(1)

        return False

    async def _send_photo(self, chat_id: str, photo_bytes: bytes, caption: str, parse_mode: str = "HTML") -> bool:
        """Send a photo with caption via Telegram Bot API."""
        if not chat_id:
            return False

        for attempt in range(2):
            try:
                resp = await self._client.post(
                    f"{self._base_url}/sendPhoto",
                    data={
                        "chat_id": chat_id,
                        "caption": caption[:1024],  # Telegram caption limit
                        "parse_mode": parse_mode,
                    },
                    files={"photo": ("screenshot.png", photo_bytes, "image/png")},
                )
                data = resp.json()
                if data.get("ok"):
                    return True
                logger.warning(f"Telegram sendPhoto error: {data.get('description', resp.text)}")
            except Exception as e:
                logger.warning(f"Telegram sendPhoto error (attempt {attempt + 1}): {e}")
                if attempt == 0:
                    await asyncio.sleep(1)

        return False

    async def _send_animation(self, chat_id: str, file_path: str, caption: str, parse_mode: str = "HTML") -> bool:
        """Send a GIF animation via Telegram Bot API."""
        if not chat_id or not file_path or not os.path.isfile(file_path):
            return False

        for attempt in range(2):
            try:
                with open(file_path, "rb") as f:
                    resp = await self._client.post(
                        f"{self._base_url}/sendAnimation",
                        data={
                            "chat_id": chat_id,
                            "caption": caption[:1024],
                            "parse_mode": parse_mode,
                        },
                        files={"animation": ("recording.gif", f, "image/gif")},
                    )
                data = resp.json()
                if data.get("ok"):
                    return True
                logger.warning(f"Telegram sendAnimation error: {data.get('description', resp.text)}")
            except Exception as e:
                logger.warning(f"Telegram sendAnimation error (attempt {attempt + 1}): {e}")
                if attempt == 0:
                    await asyncio.sleep(1)

        return False

    # ── Helpers ──

    def _get_chat_id_for_team(self, team: str) -> str:
        """Get the chat ID for a team, falling back to default."""
        return self.team_chat_ids.get(team, self.default_chat_id)

    def _infer_team_from_issue(self, issue: str, diagnosis: Optional[dict] = None) -> Optional[str]:
        """Infer team from issue text using keyword matching."""
        text = issue.lower()
        if diagnosis:
            text += " " + str(diagnosis.get("primary_category", "")).lower()
            text += " " + str(diagnosis.get("blocker_description", "")).lower()

        if any(kw in text for kw in ("api", "500", "server", "timeout", "database", "endpoint")):
            return "Backend"
        if any(kw in text for kw in ("layout", "css", "button", "render", "ui", "display", "style", "font")):
            return "Frontend"
        if any(kw in text for kw in ("usability", "confusing", "unclear", "frustrat", "unintuitive")):
            return "UX"
        if any(kw in text for kw in ("mobile", "touch", "swipe", "responsive", "tap")):
            return "Mobile"
        if any(kw in text for kw in ("dns", "cdn", "hosting", "ssl", "certificate", "domain")):
            return "Infrastructure"
        return None

    def _is_rate_limited(self, key: str) -> bool:
        """Check if we've sent to this key recently."""
        last = self._last_sent.get(key, 0)
        return (time.time() - last) < self._rate_limit_seconds

    async def _broadcast_alert_event(self, channel: str, severity: str, team: str):
        """Broadcast a WebSocket event when alert is sent (for dashboard toast)."""
        if self.websocket_broadcast:
            try:
                await self.websocket_broadcast({
                    "type": "alert_sent",
                    "channel": channel,
                    "severity": severity,
                    "team": team,
                    "timestamp": time.time(),
                })
            except Exception as e:
                logger.debug(f"Failed to broadcast alert event: {e}")

    @staticmethod
    def _escape_html(text: str) -> str:
        """Escape HTML special characters for Telegram HTML parse mode."""
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

    # ── Alert methods ──

    async def send_issue_alert(
        self,
        root_cause: dict,
        test_id: str,
        screenshot_b64: Optional[str] = None,
        gif_path: Optional[str] = None,
    ) -> bool:
        """Send a rich alert for a root cause issue, with optional screenshot/GIF."""
        if not self.enabled:
            return False

        team = root_cause.get("team", "UX")
        severity = root_cause.get("severity", "P2")
        emoji = SEVERITY_EMOJI.get(severity, "\u26aa")
        chat_id = self._get_chat_id_for_team(team)

        repro_steps = root_cause.get("reproduction_steps", [])
        steps_text = "\n".join(f"{i + 1}. {self._escape_html(s)}" for i, s in enumerate(repro_steps[:5]))

        component = self._escape_html(root_cause.get("affected_component", "Unknown"))
        cause_text = self._escape_html(root_cause.get("root_cause", "Unknown"))
        is_recurring = "Yes" if root_cause.get("is_recurring") else "No"

        lines = [
            f"{emoji} <b>{severity} Issue Detected</b>",
            "",
            f"<b>Team:</b> {team}",
            f"<b>Severity:</b> {severity}",
            f"<b>Component:</b> {component}",
            f"<b>Recurring:</b> {is_recurring}",
            "",
            f"<b>Root Cause:</b>\n{cause_text}",
        ]

        if steps_text:
            lines.append(f"\n<b>Reproduction Steps:</b>\n{steps_text}")

        fix = root_cause.get("suggested_fix")
        if fix:
            lines.append(f"\n<b>Suggested Fix:</b>\n{self._escape_html(fix)}")

        diagnosis = root_cause.get("exit_diagnosis")
        if diagnosis:
            lines.append(
                f"\n<b>Exit Diagnosis:</b>\n"
                f"Category: <code>{diagnosis.get('primary_category', 'UNKNOWN')}</code>\n"
                f"Confidence: {diagnosis.get('confidence', 0):.0%}\n"
                f"Blocker: {self._escape_html(diagnosis.get('blocker_description', 'N/A'))}"
            )

        lines.append(f"\n<i>Test ID: {test_id} | Versus.AI</i>")

        text = "\n".join(lines)

        # Try sending with screenshot/GIF attachment
        success = False
        if screenshot_b64:
            try:
                # Decode base64 screenshot
                b64_data = screenshot_b64
                if ";base64," in b64_data:
                    b64_data = b64_data.split(";base64,", 1)[1]
                photo_bytes = base64.b64decode(b64_data)
                success = await self._send_photo(chat_id, photo_bytes, text)
            except Exception as e:
                logger.warning(f"Screenshot upload failed, falling back to text: {e}")

        if not success and gif_path:
            success = await self._send_animation(chat_id, gif_path, text)

        if not success:
            success = await self._send_message(chat_id, text)

        if success:
            await self._broadcast_alert_event(f"telegram-{team.lower()}", severity, team)

        return success

    async def send_realtime_issue(
        self,
        persona_name: str,
        site_url: str,
        issue: str,
        step: int,
        screenshot_b64: Optional[str] = None,
        emotional_state: Optional[str] = None,
        metric_value: Optional[int] = None,
        diagnosis: Optional[dict] = None,
        team: Optional[str] = None,
    ) -> bool:
        """Send a real-time alert when an issue is detected during test execution.

        Rate-limited to max 1 per 10s per team to prevent flooding.
        """
        if not self.enabled:
            return False

        # Infer team if not provided
        if not team:
            team = self._infer_team_from_issue(issue, diagnosis)

        rate_key = team or "default"
        if self._is_rate_limited(rate_key):
            logger.debug(f"Rate-limited: skipping real-time alert for {persona_name} (team={rate_key})")
            return False

        chat_id = self._get_chat_id_for_team(team) if team else self.default_chat_id

        emotion_emoji = EMOTION_EMOJI.get(emotional_state, "\U0001f916")
        metric_bar = self._render_metric_bar(metric_value or 0)
        safe_issue = self._escape_html(issue[:300])

        lines = [
            f"{emotion_emoji} <b>Live Issue</b> | {self._escape_html(persona_name)} (Step {step})",
            f"Site: <code>{self._escape_html(site_url)}</code>",
            f"Metric: {metric_bar} ({metric_value}/10)",
            f"<blockquote>{safe_issue}</blockquote>",
        ]

        if diagnosis:
            cat = diagnosis.get("primary_category", "?")
            conf = diagnosis.get("confidence", 0)
            lines.append(f"<i>Diagnosis: <code>{cat}</code> ({conf:.0%} confidence)</i>")

        text = "\n".join(lines)
        success = await self._send_message(chat_id, text)

        if success:
            self._last_sent[rate_key] = time.time()
            await self._broadcast_alert_event("telegram-live", "LIVE", team or "System")

        return success

    async def send_test_summary(
        self,
        test_id: str,
        target_results: Optional[Dict[str, dict]] = None,
        root_causes: Optional[List[dict]] = None,
    ) -> bool:
        """Send end-of-test summary to default group."""
        if not self.enabled:
            return False

        root_causes = root_causes or []

        p0_count = sum(1 for rc in root_causes if rc.get("severity") == "P0")
        p1_count = sum(1 for rc in root_causes if rc.get("severity") == "P1")
        p2_count = sum(1 for rc in root_causes if rc.get("severity") == "P2")

        if p0_count > 0:
            status_emoji = "\U0001f6a8"
            status_text = "CRITICAL ISSUES FOUND"
        elif p1_count > 0:
            status_emoji = "\u26a0\ufe0f"
            status_text = "Issues Detected"
        else:
            status_emoji = "\u2705"
            status_text = "Test Complete"

        top_issues = []
        for rc in root_causes[:5]:
            sev = rc.get("severity", "P2")
            emoji = SEVERITY_EMOJI.get(sev, "\u26aa")
            cause = self._escape_html(rc.get("root_cause", "Unknown")[:60])
            top_issues.append(f"{emoji} [{sev}] {cause} ({rc.get('team', '?')})")
        issues_text = "\n".join(top_issues) if top_issues else "No issues detected"

        lines = [
            f"{status_emoji} <b>{status_text} — Test Summary</b>",
            "",
        ]

        if target_results:
            for tr in target_results.values():
                name = tr.get("target_name") or tr.get("url") or tr.get("target_id", "Target")
                completion = tr.get("completion_rate", 0)
                delta = tr.get("delta_vs_control")
                delta_text = f" (Δ {delta:+.1f})" if delta is not None else ""
                lines.append(f"<b>{self._escape_html(str(name))}:</b> {completion:.0%} completion{delta_text}")
        else:
            lines.append("<b>Targets:</b> N/A")

        lines.extend([
            f"<b>Issues:</b> {p0_count} P0 / {p1_count} P1 / {p2_count} P2",
            f"<b>Total:</b> {len(root_causes)} root causes",
            "",
            f"<b>Top Issues:</b>\n{issues_text}",
            "",
            f"<i>Test ID: {test_id} | Versus.AI</i>",
        ])

        text = "\n".join(lines)
        success = await self._send_message(self.default_chat_id, text)

        if success:
            await self._broadcast_alert_event("telegram-summary", "SUMMARY", "System")

        return success

    async def send_test_started(
        self,
        test_id: str,
        persona_names: List[str],
        urls: List[str],
        network_profile: str = "4G",
        device_profile: str = "Mobile",
        source: str = "dashboard",
    ) -> bool:
        """Send 'test started' notification to default group."""
        if not self.enabled:
            return False

        personas_text = ", ".join(persona_names[:6])
        urls_text = "\n".join(f"  \u2022 <code>{self._escape_html(u)}</code>" for u in urls[:4])

        lines = [
            "\U0001f680 <b>Test Run Started</b>",
            "",
            f"<b>Personas:</b> {self._escape_html(personas_text)}",
            f"<b>URLs:</b>\n{urls_text}",
            f"<b>Network:</b> {network_profile}",
            f"<b>Device:</b> {device_profile}",
            f"<b>Source:</b> {source}",
            "",
            f"<i>Test ID: {test_id} | Versus.AI</i>",
        ]

        text = "\n".join(lines)
        success = await self._send_message(self.default_chat_id, text)

        if success:
            await self._broadcast_alert_event("telegram-started", "STARTED", "System")

        return success

    async def send_error_alert(
        self,
        context: str,
        error_message: str,
        test_id: Optional[str] = None,
    ) -> bool:
        """Send error/failure alert to default group."""
        if not self.enabled:
            return False

        safe_error = self._escape_html(error_message[:500])
        lines = [
            "\u274c <b>Error Alert</b>",
            "",
            f"<b>Context:</b> {self._escape_html(context)}",
            f"<b>Error:</b>\n<pre>{safe_error}</pre>",
        ]

        if test_id:
            lines.append(f"\n<i>Test ID: {test_id} | Versus.AI</i>")
        else:
            lines.append(f"\n<i>Versus.AI</i>")

        text = "\n".join(lines)
        success = await self._send_message(self.default_chat_id, text)

        if success:
            await self._broadcast_alert_event("telegram-error", "ERROR", "System")

        return success

    async def send_ci_alert(
        self,
        ci_run_id: str,
        project_name: str,
        repo: str,
        ref: str,
        sha: str,
        status: str,
        target_results: Optional[Dict[str, dict]] = None,
        root_causes: Optional[list] = None,
        pr_number: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> bool:
        """Send CI pipeline result alert to default group."""
        if not self.enabled:
            return False

        if status == "completed":
            emoji = "\u2705"
        elif status == "failed":
            emoji = "\u274c"
        else:
            emoji = "\U0001f504"

        safe_project = self._escape_html(project_name)
        safe_repo = self._escape_html(repo)

        lines = [
            f"{emoji} <b>CI Pipeline — {status.upper()}</b>",
            "",
            f"<b>Project:</b> {safe_project}",
            f"<b>Repo:</b> <code>{safe_repo}</code>",
            f"<b>Ref:</b> <code>{self._escape_html(ref)}</code>",
            f"<b>SHA:</b> <code>{self._escape_html(sha[:8])}</code>",
        ]

        if pr_number:
            lines.append(f"<b>PR:</b> #{pr_number}")

        if target_results:
            for tr in target_results.values():
                name = tr.get("target_name") or tr.get("url") or tr.get("target_id", "Target")
                completion = tr.get("completion_rate", 0)
                delta = tr.get("delta_vs_control")
                delta_text = f" (Δ {delta:+.1f})" if delta is not None else ""
                lines.append(f"<b>{self._escape_html(str(name))}:</b> {completion:.0%}{delta_text}")

        if root_causes:
            top = []
            for rc in root_causes[:3]:
                rc_dict = rc if isinstance(rc, dict) else (rc.model_dump() if hasattr(rc, "model_dump") else {})
                sev = rc_dict.get("severity", "P2")
                cause = self._escape_html(rc_dict.get("root_cause", "Unknown")[:50])
                top.append(f"  {SEVERITY_EMOJI.get(sev, '')} [{sev}] {cause}")
            lines.append(f"\n<b>Top Issues:</b>\n" + "\n".join(top))

        if error_message:
            lines.append(f"\n<b>Error:</b> <pre>{self._escape_html(error_message[:300])}</pre>")

        lines.append(f"\n<i>CI Run: {ci_run_id} | Versus.AI</i>")

        text = "\n".join(lines)
        success = await self._send_message(self.default_chat_id, text)

        if success:
            await self._broadcast_alert_event("telegram-ci", "CI", "System")

        return success

    def _render_metric_bar(self, value: int) -> str:
        """Render a text-based metric bar."""
        filled = min(10, max(0, value))
        return "\u2588" * filled + "\u2591" * (10 - filled)
