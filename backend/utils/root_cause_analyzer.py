"""Root Cause Analyzer - LLM-powered bug classification and team routing.

Analyzes UX issues detected by personas and classifies them by:
- Team responsibility (Frontend/Backend/UX/Infrastructure/Mobile)
- Severity level (P0/P1/P2)
- Root cause description
- Reproduction steps (now from actual browser actions)
- Suggested fix
- Historical context (similar past issues)
- Video recording for debugging
"""
import json
import logging
from typing import List, Dict, Any, Optional
from openai import AsyncOpenAI

from backend.config import get_settings
from backend.models import RootCause, RelatedIssue
from backend.utils.issue_repository import IssueRepository
from backend.utils.openai_compat import token_limit_kwargs


# Team → Owner mapping for escalation routing
TEAM_OWNERS = {
    "Frontend": {"owner": "Frontend Team Lead", "channel": "#frontend-alerts"},
    "Backend": {"owner": "Backend Team Lead", "channel": "#backend-alerts"},
    "UX": {"owner": "UX Team Lead", "channel": "#ux-alerts"},
    "Infrastructure": {"owner": "Infra Team Lead", "channel": "#infra-alerts"},
    "Mobile": {"owner": "Mobile Team Lead", "channel": "#mobile-alerts"},
}


class RootCauseAnalyzer:
    """Analyzes UX issues and performs root cause classification with historical context."""

    def __init__(self):
        """Initialize LLM client and IssueRepository for root cause analysis via MaynorAPI."""
        from backend.utils.llm_factory import LLMFactory
        from backend.config import get_settings

        settings = get_settings()
        factory = LLMFactory()
        self.client = factory.get_primary_async_client()

        if not self.client:
             raise ValueError(
                "No primary AI provider configured. Set OPENAI_API_KEY (official) or MAYNOR_API_KEY (maynor)."
            )
        self.model_name = settings.ROOT_CAUSE_ANALYSIS_MODEL
        self.logger = logging.getLogger(__name__)

        # Issue repository for storing and finding historical issues
        self.issue_repository = IssueRepository()

    async def analyze_issues(
        self,
        issues: List[Dict[str, Any]],
        test_id: Optional[str] = None,
        network_profile: Optional[str] = None,
        network_errors: Optional[List[Dict[str, Any]]] = None,
        performance_summary: Optional[Dict[str, Any]] = None,
        accessibility_summary: Optional[Dict[str, Any]] = None,
    ) -> List[RootCause]:
        """
        Analyze detected issues and generate root cause reports with historical context.

        Args:
            issues: List of issue dicts with persona, site, issue description,
                   and optionally reproduction_steps and video_path
            test_id: Test run ID for storing issues in repository

        Returns:
            List of RootCause objects with team assignments, severity, and related issues
        """
        if not issues:
            return []

        # Annotate issues with network attribution if profile provided
        if network_profile:
            from backend.utils.network_diagnostics import NetworkDiagnostics
            net_diag = NetworkDiagnostics()
            issues = net_diag.annotate_issues(issues, network_profile)

        # Group issues by similarity
        grouped_issues = self._group_similar_issues(issues)

        # Build supplemental context from monitoring data
        monitoring_context = self._build_monitoring_context(
            network_errors, performance_summary, accessibility_summary
        )

        # Analyze each unique issue
        root_causes = []
        for issue_group in grouped_issues:
            try:
                root_cause = await self._analyze_single_issue(
                    issue_group, test_id, network_profile, monitoring_context
                )
                if root_cause:
                    root_causes.append(root_cause)
            except Exception as e:
                self.logger.error(f"Error analyzing issue: {e}", exc_info=True)

        return root_causes

    def _build_monitoring_context(
        self,
        network_errors: Optional[List[Dict[str, Any]]] = None,
        performance_summary: Optional[Dict[str, Any]] = None,
        accessibility_summary: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Build supplemental context from Sprint 1 monitoring data."""
        parts = []

        if network_errors:
            lines = ["NETWORK ERRORS DETECTED:"]
            for err in network_errors[:10]:
                status = err.get("status", 0)
                url = err.get("url", "?")[:80]
                error_text = err.get("error_text", "")
                if status > 0:
                    lines.append(f"  - HTTP {status} on {url}")
                elif error_text:
                    lines.append(f"  - {error_text} on {url}")
            parts.append("\n".join(lines))

        if performance_summary and performance_summary.get("has_data"):
            worst = performance_summary.get("worst_metrics", {})
            profile = performance_summary.get("network_profile", "4G")
            thresholds = performance_summary.get("thresholds", {})
            lines = [f"PERFORMANCE METRICS (network: {profile}):"]
            for metric, value in worst.items():
                threshold = thresholds.get(metric, "N/A")
                unit = "ms" if metric != "CLS" else ""
                exceeded = value > threshold if isinstance(threshold, (int, float)) else False
                flag = " ⚠ EXCEEDED" if exceeded else ""
                lines.append(f"  - {metric}: {value}{unit} (threshold: {threshold}{unit}){flag}")
            parts.append("\n".join(lines))

        if accessibility_summary and accessibility_summary.get("has_issues"):
            violations = accessibility_summary.get("violations", [])
            lines = [f"ACCESSIBILITY VIOLATIONS ({accessibility_summary.get('total_violations', 0)} total):"]
            for v in violations[:5]:
                lines.append(f"  - [{v.get('impact', '?')}] {v.get('help', v.get('description', ''))}")
            parts.append("\n".join(lines))

        return "\n\n".join(parts)

    def _group_similar_issues(self, issues: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
        """
        Group similar issues together to avoid duplicate analysis.

        Args:
            issues: List of issue dicts

        Returns:
            List of issue groups (each group is a list of similar issues)
        """
        # Simple grouping by issue text for now
        # In production, could use embeddings or fuzzy matching
        grouped = {}
        for issue in issues:
            issue_text = issue.get("issue", "")
            # Normalize issue text
            key = issue_text.lower().strip()

            if key not in grouped:
                grouped[key] = []
            grouped[key].append(issue)

        return list(grouped.values())

    async def _find_similar_historical_issues(
        self,
        issue_text: str,
        test_id: Optional[str] = None
    ) -> List[RelatedIssue]:
        """
        Find similar issues from past test runs.

        Args:
            issue_text: The current issue text to match against
            test_id: Current test ID to exclude from results

        Returns:
            List of RelatedIssue objects with similarity scores
        """
        try:
            similar = await self.issue_repository.find_similar_issues(
                issue_text=issue_text,
                similarity_threshold=0.7,
                limit=5,
                exclude_test_id=test_id,
                days_back=30
            )

            related_issues = []
            for issue in similar:
                related_issues.append(RelatedIssue(
                    issue_id=issue.get("id", ""),
                    issue_text=issue.get("issue_text", "")[:100],  # Truncate for display
                    similarity_score=issue.get("similarity_score", 0.0),
                    team=issue.get("team", "Unknown"),
                    severity=issue.get("severity", "P2"),
                    created_at=issue.get("created_at", ""),
                    occurrence_count=issue.get("occurrence_count", 1),
                    resolved=issue.get("resolved_at") is not None
                ))

            return related_issues

        except Exception as e:
            self.logger.error(f"Error finding similar issues: {e}", exc_info=True)
            return []

    def _format_historical_context(self, related_issues: List[RelatedIssue]) -> str:
        """
        Format related issues into a prompt section for the LLM.

        Args:
            related_issues: List of RelatedIssue objects

        Returns:
            Formatted string for inclusion in the analysis prompt
        """
        if not related_issues:
            return ""

        lines = ["SIMILAR HISTORICAL ISSUES FOUND:"]
        for issue in related_issues:
            status = "✓ Resolved" if issue.resolved else "⚠ Unresolved"
            lines.append(
                f"- {issue.issue_id}: \"{issue.issue_text}\" "
                f"(Team: {issue.team}, Severity: {issue.severity}, "
                f"Occurrences: {issue.occurrence_count}, {status})"
            )

        lines.append("")
        lines.append(
            "Consider if this issue is related to any of the above. "
            "If so, mention the related issue ID in your analysis."
        )

        return "\n".join(lines)

    async def _analyze_single_issue(
        self,
        issue_group: List[Dict[str, Any]],
        test_id: Optional[str] = None,
        network_profile: Optional[str] = None,
        monitoring_context: str = "",
    ) -> RootCause:
        """
        Analyze a single issue group and generate root cause with historical context.

        Args:
            issue_group: List of similar issues (may include reproduction_steps and video_path)
            test_id: Test run ID for storing in repository

        Returns:
            RootCause object with historical context
        """
        # Get representative issue
        representative = issue_group[0]
        issue_text = representative.get("issue", "")
        affected_personas = [i.get("persona", "") for i in issue_group]
        affected_sites = list(set([i.get("site", "") for i in issue_group]))
        target_ids = list(set([i.get("target_id", "") for i in issue_group if i.get("target_id")]))

        # Get actual reproduction steps, video, and exit diagnosis from agent results
        actual_reproduction_steps = representative.get("reproduction_steps", [])
        video_path = representative.get("video_path")
        exit_diagnosis = representative.get("exit_diagnosis")

        # Find similar historical issues
        related_issues = await self._find_similar_historical_issues(issue_text, test_id)
        historical_context = self._format_historical_context(related_issues)

        # Check if this is a recurring issue
        is_recurring = False
        total_occurrences = 1
        if related_issues:
            # If we found highly similar issues (>0.85), consider it recurring
            high_similarity = [i for i in related_issues if i.similarity_score >= 0.85]
            if high_similarity:
                is_recurring = True
                # Sum up occurrences from similar issues
                total_occurrences = sum(i.occurrence_count for i in high_similarity) + 1

                # Increment occurrence count on the most similar issue
                most_similar = high_similarity[0]
                await self.issue_repository.increment_occurrence(most_similar.issue_id)

        # Build analysis prompt
        prompt = f"""
You are a UX issue analyzer. Analyze this UX issue and provide a detailed root cause analysis.

ISSUE DETECTED:
{issue_text}

AFFECTED PERSONAS:
{', '.join(affected_personas)}

AFFECTED SITES:
{', '.join(affected_sites)}

{f"NETWORK CONDITION: {network_profile} — slowness on Slow3G/3G may be expected, not a bug. Only flag performance issues that exceed 3x typical load time for the profile." if network_profile else ""}

{historical_context}

{f"EXIT DIAGNOSIS:" + chr(10) + f"Category: {exit_diagnosis.get('primary_category', 'N/A')}" + chr(10) + f"Confidence: {exit_diagnosis.get('confidence', 0):.0%}" + chr(10) + f"Blocker: {exit_diagnosis.get('blocker_description', 'N/A')}" + chr(10) + f"Evidence: {', '.join(exit_diagnosis.get('evidence', []))}" if exit_diagnosis else ""}

{monitoring_context}

PROVIDE YOUR ANALYSIS IN THIS EXACT JSON FORMAT:
{{
  "team": "Frontend|Backend|UX|Infrastructure|Mobile",
  "severity": "P0|P1|P2",
  "root_cause": "Short description of root cause (50 chars max)",
  "affected_component": "Specific component affected (e.g., SignupForm, LoginButton)",
  "reproduction_steps": [
    "Step 1",
    "Step 2",
    "Step 3"
  ],
  "suggested_fix": "Recommended fix (100 chars max)",
  "historical_context": "If related to past issues, explain the connection (or null if no relation)"
}}

SEVERITY DEFINITIONS:
- P0: Blocks signup completion, security issue, or accessibility violation
- P1: Significant UX degradation, affects multiple users
- P2: Minor annoyance, cosmetic issue

TEAM ASSIGNMENT RULES:
- Frontend: UI components, layout, styling, client-side validation
- Backend: API issues, server errors, data validation
- UX: Design inconsistency, unclear copy, confusing flows
- Infrastructure: Performance, network issues, CDN problems
- Mobile: Mobile-specific rendering, touch targets, viewport issues

{"NOTE: This appears to be a RECURRING issue that has occurred " + str(total_occurrences) + " times. Consider escalating severity." if is_recurring else ""}

Respond with ONLY the JSON object, no additional text.
"""

        # Call LLM via MaynorAPI (OpenAI-compatible)
        response = await self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {"role": "system", "content": "You are a UX issue analyzer. Respond with ONLY valid JSON."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            **token_limit_kwargs(self.model_name, 1024),
        )
        response_text = response.choices[0].message.content.strip()

        # Extract JSON from response
        # Try to find JSON block
        if "```json" in response_text:
            json_start = response_text.find("```json") + 7
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()
        elif "```" in response_text:
            json_start = response_text.find("```") + 3
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()

        # Parse JSON and create RootCause
        try:
            data = json.loads(response_text)

            # Use actual browser actions if available, otherwise use AI-generated steps
            final_reproduction_steps = actual_reproduction_steps if actual_reproduction_steps else data.get("reproduction_steps", [])

            team = data.get("team", "UX")
            team_info = TEAM_OWNERS.get(team, {})
            root_cause = RootCause(
                team=team,
                severity=data.get("severity", "P2"),
                root_cause=data.get("root_cause", issue_text[:50]),
                affected_component=data.get("affected_component", "Unknown"),
                reproduction_steps=final_reproduction_steps,
                suggested_fix=data.get("suggested_fix", "Manual investigation required"),
                affected_sites=affected_sites,
                target_ids=target_ids,
                related_issues=related_issues,
                occurrence_count=total_occurrences,
                is_recurring=is_recurring,
                historical_context=data.get("historical_context"),
                owner=team_info.get("owner"),
                suggested_channel=team_info.get("channel"),
            )

            # Store issue in repository with actual reproduction steps and video
            if test_id:
                try:
                    stored_issue = await self.issue_repository.store_issue(
                        test_id=test_id,
                        issue_text=issue_text,
                        persona=affected_personas[0] if affected_personas else "Unknown",
                        site=affected_sites[0] if affected_sites else "Unknown",
                        team=root_cause.team,
                        severity=root_cause.severity,
                        root_cause=root_cause.root_cause,
                        affected_component=root_cause.affected_component,
                        suggested_fix=root_cause.suggested_fix,
                        reproduction_steps=final_reproduction_steps,
                        video_path=video_path
                    )
                    # Set the issue ID from the stored record
                    root_cause.issue_id = stored_issue.get("id")
                except Exception as e:
                    self.logger.error(f"Failed to store issue: {e}", exc_info=True)

            return root_cause

        except json.JSONDecodeError as e:
            self.logger.error(f"Failed to parse LLM response: {e}", exc_info=True)
            self.logger.debug(f"Response text: {response_text}")

            # Fallback to basic root cause
            fallback_team = self.classify_team(issue_text)
            fallback_info = TEAM_OWNERS.get(fallback_team, {})
            return RootCause(
                team=fallback_team,
                severity="P2",
                root_cause=issue_text[:50],
                affected_component="Unknown",
                reproduction_steps=actual_reproduction_steps or ["Issue detected during automated test"],
                suggested_fix="Manual investigation required",
                affected_sites=affected_sites,
                target_ids=target_ids,
                related_issues=related_issues,
                occurrence_count=total_occurrences,
                is_recurring=is_recurring,
                owner=fallback_info.get("owner"),
                suggested_channel=fallback_info.get("channel"),
            )

    def classify_team(self, issue_text: str) -> str:
        """
        Quick rule-based team classification (fallback for when Gemini is unavailable).

        Args:
            issue_text: Issue description

        Returns:
            Team name
        """
        issue_lower = issue_text.lower()

        # CAPTCHA / anti-bot indicators
        if any(keyword in issue_lower for keyword in [
            "captcha", "recaptcha", "hcaptcha", "verify you're human",
            "robot", "bot detection", "cloudflare", "challenge"
        ]):
            return "Infrastructure"

        # Frontend indicators
        if any(keyword in issue_lower for keyword in ["text", "button", "font", "color", "layout", "css"]):
            return "Frontend"

        # Mobile indicators
        if any(keyword in issue_lower for keyword in ["mobile", "touch", "viewport", "responsive"]):
            return "Mobile"

        # Backend indicators
        if any(keyword in issue_lower for keyword in ["api", "server", "error 500", "timeout"]):
            return "Backend"

        # Security indicators
        if any(keyword in issue_lower for keyword in ["https", "security", "privacy", "mfa"]):
            return "Backend"

        # Performance indicators
        if any(keyword in issue_lower for keyword in ["slow", "performance", "load time"]):
            return "Infrastructure"

        # Default to UX
        return "UX"
