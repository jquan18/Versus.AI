"""
Slack Notifier - Rich Block Kit messages for team-routed UX issue alerts.

Sends alerts to team-specific Slack channels via incoming webhooks:
- Per-issue alerts with severity, team, root cause, screenshot
- Real-time alerts during test execution (rate-limited)
- End-of-test summary with completion rates and root causes
"""
import asyncio
import logging
import time
from typing import Optional, Dict, Any, List

import httpx

from backend.config import get_settings

logger = logging.getLogger(__name__)

# Severity emoji mapping
SEVERITY_EMOJI = {
    "P0": ":red_circle:",
    "P1": ":large_orange_circle:",
    "P2": ":large_yellow_circle:",
}

# Emotional state emoji
EMOTION_EMOJI = {
    "calm": ":slightly_smiling_face:",
    "uneasy": ":neutral_face:",
    "frustrated": ":confused:",
    "distressed": ":worried:",
    "breaking": ":rage:",
}


class SlackNotifier:
    """Sends rich Slack alerts via incoming webhooks with team routing."""

    def __init__(self, websocket_broadcast=None):
        settings = get_settings()
        self.enabled = settings.SLACK_ENABLED
        self.default_webhook = settings.SLACK_DEFAULT_WEBHOOK_URL
        self.websocket_broadcast = websocket_broadcast

        # Team-specific webhooks
        self.team_webhooks: Dict[str, str] = {}
        if settings.SLACK_FRONTEND_WEBHOOK_URL:
            self.team_webhooks["Frontend"] = settings.SLACK_FRONTEND_WEBHOOK_URL
        if settings.SLACK_BACKEND_WEBHOOK_URL:
            self.team_webhooks["Backend"] = settings.SLACK_BACKEND_WEBHOOK_URL
        if settings.SLACK_UX_WEBHOOK_URL:
            self.team_webhooks["UX"] = settings.SLACK_UX_WEBHOOK_URL
        if settings.SLACK_INFRA_WEBHOOK_URL:
            self.team_webhooks["Infrastructure"] = settings.SLACK_INFRA_WEBHOOK_URL
        if settings.SLACK_MOBILE_WEBHOOK_URL:
            self.team_webhooks["Mobile"] = settings.SLACK_MOBILE_WEBHOOK_URL

        # Rate limiting for real-time alerts (max 1 per 10s per channel)
        self._last_sent: Dict[str, float] = {}
        self._rate_limit_seconds = 10

        self._client = httpx.AsyncClient(timeout=10.0)

    def _get_webhook_for_team(self, team: str) -> Optional[str]:
        """Get the webhook URL for a team, falling back to default."""
        return self.team_webhooks.get(team, self.default_webhook)

    def _is_rate_limited(self, channel_key: str) -> bool:
        """Check if we've sent to this channel recently."""
        last = self._last_sent.get(channel_key, 0)
        return (time.time() - last) < self._rate_limit_seconds

    async def _post_webhook(self, webhook_url: str, payload: dict) -> bool:
        """POST payload to Slack webhook with one retry."""
        if not webhook_url:
            logger.debug("No webhook URL configured, skipping Slack alert")
            return False

        for attempt in range(2):
            try:
                resp = await self._client.post(webhook_url, json=payload)
                if resp.status_code == 200:
                    return True
                logger.warning(f"Slack webhook returned {resp.status_code}: {resp.text}")
            except Exception as e:
                logger.warning(f"Slack webhook error (attempt {attempt+1}): {e}")
                if attempt == 0:
                    await asyncio.sleep(1)

        return False

    async def _broadcast_slack_event(self, channel: str, severity: str, team: str):
        """Broadcast a WebSocket event when Slack alert is sent (for dashboard toast)."""
        if self.websocket_broadcast:
            try:
                await self.websocket_broadcast({
                    "type": "slack_alert_sent",
                    "channel": channel,
                    "severity": severity,
                    "team": team,
                    "timestamp": time.time(),
                })
            except Exception as e:
                logger.debug(f"Failed to broadcast slack event: {e}")

    async def send_issue_alert(
        self,
        root_cause: dict,
        test_id: str,
        screenshot_b64: Optional[str] = None,
        gif_path: Optional[str] = None,
    ) -> bool:
        """Send a rich Block Kit alert for a root cause issue."""
        if not self.enabled:
            return False

        team = root_cause.get("team", "UX")
        severity = root_cause.get("severity", "P2")
        emoji = SEVERITY_EMOJI.get(severity, ":white_circle:")
        webhook = self._get_webhook_for_team(team)

        repro_steps = root_cause.get("reproduction_steps", [])
        steps_text = "\n".join(f"{i+1}. {s}" for i, s in enumerate(repro_steps[:5]))

        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"{emoji} {severity} Issue Detected",
                }
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Team:*\n{team}"},
                    {"type": "mrkdwn", "text": f"*Severity:*\n{severity}"},
                    {"type": "mrkdwn", "text": f"*Component:*\n{root_cause.get('affected_component', 'Unknown')}"},
                    {"type": "mrkdwn", "text": f"*Recurring:*\n{'Yes' if root_cause.get('is_recurring') else 'No'}"},
                ]
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Root Cause:*\n{root_cause.get('root_cause', 'Unknown')}"
                }
            },
        ]

        if steps_text:
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Reproduction Steps:*\n{steps_text}"
                }
            })

        fix = root_cause.get("suggested_fix")
        if fix:
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Suggested Fix:*\n{fix}"
                }
            })

        # Exit diagnosis section (if available)
        diagnosis = root_cause.get("exit_diagnosis")
        if diagnosis:
            diag_text = (
                f"*Exit Diagnosis:*\n"
                f"Category: `{diagnosis.get('primary_category', 'UNKNOWN')}`\n"
                f"Confidence: {diagnosis.get('confidence', 0):.0%}\n"
                f"Blocker: {diagnosis.get('blocker_description', 'N/A')}"
            )
            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn", "text": diag_text}
            })

        blocks.append({
            "type": "context",
            "elements": [
                {"type": "mrkdwn", "text": f"Test ID: `{test_id}` | Versus.AI Automated UX Testing"}
            ]
        })

        payload = {"blocks": blocks}
        success = await self._post_webhook(webhook, payload)

        if success:
            channel = self._channel_name_for_team(team)
            await self._broadcast_slack_event(channel, severity, team)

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
    ) -> bool:
        """Send a real-time alert when an issue is detected during test execution.

        Rate-limited to max 1 per 10s per channel to prevent flooding.
        """
        if not self.enabled:
            return False

        # Use default channel for real-time alerts
        webhook = self.default_webhook
        channel_key = webhook or "default"

        if self._is_rate_limited(channel_key):
            logger.debug(f"Rate-limited: skipping real-time alert for {persona_name}")
            return False

        emotion_emoji = EMOTION_EMOJI.get(emotional_state, ":robot_face:")
        metric_bar = self._render_metric_bar(metric_value or 0)

        blocks = [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f"{emotion_emoji} *Live Issue* | {persona_name} (Step {step})\n"
                        f"Site: `{site_url}`\n"
                        f"Metric: {metric_bar} ({metric_value}/10)\n"
                        f"> {issue[:300]}"
                    )
                }
            },
        ]

        if diagnosis:
            blocks.append({
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": (
                            f"Diagnosis: `{diagnosis.get('primary_category', '?')}` "
                            f"({diagnosis.get('confidence', 0):.0%} confidence)"
                        )
                    }
                ]
            })

        payload = {"blocks": blocks}
        success = await self._post_webhook(webhook, payload)

        if success:
            self._last_sent[channel_key] = time.time()
            await self._broadcast_slack_event("#live-alerts", "LIVE", "System")

        return success

    async def send_test_summary(
        self,
        test_id: str,
        deriv_rate: float,
        competitor_rate: float,
        root_causes: list,
    ) -> bool:
        """Send end-of-test summary to default channel."""
        if not self.enabled:
            return False

        webhook = self.default_webhook
        p0_count = sum(1 for rc in root_causes if rc.get("severity") == "P0")
        p1_count = sum(1 for rc in root_causes if rc.get("severity") == "P1")
        p2_count = sum(1 for rc in root_causes if rc.get("severity") == "P2")

        # Determine overall status emoji
        if p0_count > 0:
            status_emoji = ":rotating_light:"
            status_text = "CRITICAL ISSUES FOUND"
        elif p1_count > 0:
            status_emoji = ":warning:"
            status_text = "Issues Detected"
        else:
            status_emoji = ":white_check_mark:"
            status_text = "Test Complete"

        # Top issues summary
        top_issues = []
        for rc in root_causes[:5]:
            sev = rc.get("severity", "P2")
            emoji = SEVERITY_EMOJI.get(sev, "")
            top_issues.append(
                f"{emoji} [{sev}] {rc.get('root_cause', 'Unknown')[:60]} "
                f"({rc.get('team', '?')})"
            )
        issues_text = "\n".join(top_issues) if top_issues else "No issues detected"

        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"{status_emoji} {status_text} - Test Summary",
                }
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Target Alpha:*\n{deriv_rate:.0%} completion"},
                    {"type": "mrkdwn", "text": f"*Target Bravo:*\n{competitor_rate:.0%} completion"},
                    {"type": "mrkdwn", "text": f"*Issues:*\n{p0_count} P0 / {p1_count} P1 / {p2_count} P2"},
                    {"type": "mrkdwn", "text": f"*Total:*\n{len(root_causes)} root causes"},
                ]
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Top Issues:*\n{issues_text}"
                }
            },
            {
                "type": "context",
                "elements": [
                    {"type": "mrkdwn", "text": f"Test ID: `{test_id}` | Versus.AI Automated UX Testing"}
                ]
            },
        ]

        payload = {"blocks": blocks}
        success = await self._post_webhook(webhook, payload)

        if success:
            await self._broadcast_slack_event("#test-summary", "SUMMARY", "System")

        return success

    def _render_metric_bar(self, value: int) -> str:
        """Render a text-based metric bar for Slack."""
        filled = min(10, max(0, value))
        return "\u2588" * filled + "\u2591" * (10 - filled)

    def _channel_name_for_team(self, team: str) -> str:
        """Get human-readable channel name for a team."""
        channel_map = {
            "Frontend": "#frontend-alerts",
            "Backend": "#backend-alerts",
            "UX": "#ux-alerts",
            "Infrastructure": "#infra-alerts",
            "Mobile": "#mobile-alerts",
        }
        return channel_map.get(team, "#default-alerts")
