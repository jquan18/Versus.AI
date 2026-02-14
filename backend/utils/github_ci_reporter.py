"""
GitHub CI Reporter — Post test results to GitHub PRs and Check Runs.

Provides:
- PR comments with rich markdown (completion rates, root causes, per-persona results)
- GitHub Check Run status (success/failure/action_required)
- Comment deduplication (update existing comment on re-push)
"""
import logging
from typing import Dict, Any, List, Optional

import httpx

from backend.supabase_client import supabase

logger = logging.getLogger(__name__)


class GitHubCIReporter:
    """Post CI test results to GitHub."""

    def __init__(self):
        self._client = httpx.AsyncClient(timeout=15)

    async def _get_token(self, repo: str) -> Optional[str]:
        """Get GitHub token for the repo's owner."""
        project = supabase.table("projects").select("user_id").eq("github_repo", repo).execute()
        if not project.data:
            return None
        user = supabase.table("users").select("github_access_token").eq("id", project.data[0]["user_id"]).execute()
        if not user.data:
            return None
        return user.data[0].get("github_access_token")

    def _headers(self, token: str) -> dict:
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github.v3+json",
        }

    async def create_check_run(
        self, repo: str, sha: str, status: str = "in_progress"
    ) -> Optional[int]:
        """Create a GitHub Check Run.

        Returns:
            Check Run ID if successful, None otherwise.
        """
        token = await self._get_token(repo)
        if not token:
            return None

        try:
            resp = await self._client.post(
                f"https://api.github.com/repos/{repo}/check-runs",
                json={
                    "name": "Versus.AI UX Test",
                    "head_sha": sha,
                    "status": status,
                },
                headers=self._headers(token),
            )
            if resp.status_code == 201:
                return resp.json().get("id")
        except Exception as e:
            logger.warning(f"Create check run failed: {e}")
        return None

    async def complete_check_run(
        self, repo: str, check_id: int, results: Dict[str, Any]
    ):
        """Update a Check Run with test results."""
        token = await self._get_token(repo)
        if not token:
            return

        # Determine conclusion
        root_causes = results.get("root_causes", [])
        p0_issues = [rc for rc in root_causes if self._get_severity(rc) == "P0"]
        p1_issues = [rc for rc in root_causes if self._get_severity(rc) == "P1"]

        target_results = results.get("target_results") or {}
        has_low_completion = any(
            (tr.get("completion_rate", 0) < 0.5) for tr in target_results.values()
        )

        if p0_issues:
            conclusion = "failure"
        elif p1_issues or has_low_completion:
            conclusion = "action_required"
        else:
            conclusion = "success"

        summary = self._build_check_summary(results)

        try:
            await self._client.patch(
                f"https://api.github.com/repos/{repo}/check-runs/{check_id}",
                json={
                    "status": "completed",
                    "conclusion": conclusion,
                    "output": {
                        "title": f"Versus.AI — {'Passed' if conclusion == 'success' else 'Issues Found'}",
                        "summary": summary[:65535],
                    },
                },
                headers=self._headers(token),
            )
        except Exception as e:
            logger.warning(f"Complete check run failed: {e}")

    async def post_pr_comment(
        self,
        repo: str,
        pr_number: int,
        results: Dict[str, Any],
        sha: str = "",
    ) -> Optional[int]:
        """Post or update a PR comment with test results.

        Returns:
            Comment ID if successful.
        """
        token = await self._get_token(repo)
        if not token:
            return None

        comment_body = self._build_pr_comment(results, sha)

        # Check for existing Versus.AI comment to update
        existing_comment_id = await self._find_existing_comment(repo, pr_number, token)

        try:
            if existing_comment_id:
                resp = await self._client.patch(
                    f"https://api.github.com/repos/{repo}/issues/comments/{existing_comment_id}",
                    json={"body": comment_body},
                    headers=self._headers(token),
                )
                return existing_comment_id if resp.status_code == 200 else None
            else:
                resp = await self._client.post(
                    f"https://api.github.com/repos/{repo}/issues/{pr_number}/comments",
                    json={"body": comment_body},
                    headers=self._headers(token),
                )
                if resp.status_code == 201:
                    return resp.json().get("id")
        except Exception as e:
            logger.warning(f"Post PR comment failed: {e}")

        return None

    async def _find_existing_comment(self, repo: str, pr_number: int, token: str) -> Optional[int]:
        """Find existing Versus.AI comment on a PR (for updating)."""
        try:
            resp = await self._client.get(
                f"https://api.github.com/repos/{repo}/issues/{pr_number}/comments",
                params={"per_page": 50},
                headers=self._headers(token),
            )
            if resp.status_code == 200:
                for comment in resp.json():
                    body = comment.get("body", "")
                    if "## Versus.AI" in body and "UX Test Results" in body:
                        return comment["id"]
        except Exception:
            pass
        return None

    def _build_pr_comment(self, results: Dict[str, Any], sha: str = "") -> str:
        """Build rich markdown PR comment."""
        target_results = results.get("target_results") or {}
        root_causes = results.get("root_causes", [])
        agent_results = results.get("agent_results", [])

        lines = ["## Versus.AI — UX Test Results\n"]

        # Completion table
        lines.extend(self.format_target_summary(target_results))

        # Count issues
        total_issues = sum(len(ar.get("issues_detected", [])) for ar in agent_results)
        lines.append(f"| Issues Found | {total_issues} | — |")
        lines.append("")

        # Per-persona summary
        if agent_results:
            lines.append("### Per-Persona Results")
            lines.append("| Persona | Completion | Status |")
            lines.append("|---------|-----------|--------|")
            for ar in agent_results:
                persona = ar.get("persona", "?")
                cv = ar.get("completion_verification", {})
                state = cv.get("final_state", "UNKNOWN") if cv else ("COMPLETED" if ar.get("completed") else "BLOCKED")
                icon = {"SUCCESS": "✅", "PARTIAL": "⚠️", "BLOCKED": "❌", "ERROR": "💥"}.get(state, "❓")
                lines.append(f"| {persona} | {icon} {state} | {len(ar.get('issues_detected', []))} issues |")
            lines.append("")

        # Root causes
        p0 = [rc for rc in root_causes if self._get_severity(rc) == "P0"]
        p1 = [rc for rc in root_causes if self._get_severity(rc) == "P1"]

        if p0:
            lines.append("### Critical Issues (P0)")
            for rc in p0:
                rc_text = self._get_field(rc, "root_cause")
                team = self._get_field(rc, "team")
                fix = self._get_field(rc, "suggested_fix")
                lines.append(f"- **{rc_text}** — Team: {team}")
                if fix:
                    lines.append(f"  - Fix: {fix}")
            lines.append("")

        if p1:
            lines.append("### High Priority (P1)")
            for rc in p1:
                rc_text = self._get_field(rc, "root_cause")
                team = self._get_field(rc, "team")
                lines.append(f"- **{rc_text}** — Team: {team}")
            lines.append("")

        # Visual regressions
        vr_issues = [
            issue for ar in agent_results
            for issue in ar.get("issues_detected", [])
            if "Visual regression" in str(issue)
        ]
        if vr_issues:
            lines.append("### Visual Regressions")
            for vr in vr_issues[:5]:
                lines.append(f"- {vr}")
            lines.append("")

        # Footer
        lines.append("---")
        if sha:
            lines.append(f"*Tested commit: `{sha[:8]}` by [Versus.AI](https://versus.ai)*")
        else:
            lines.append("*Tested by [Versus.AI](https://versus.ai)*")

        return "\n".join(lines)

    def _build_check_summary(self, results: Dict[str, Any]) -> str:
        """Build summary for GitHub Check Run output."""
        lines = []
        target_results = results.get("target_results") or {}
        root_causes = results.get("root_causes", [])

        if target_results:
            lines.append("**Completion Rates:**")
            for tr in target_results.values():
                name = tr.get("target_name") or tr.get("url") or tr.get("target_id")
                lines.append(f"- {name}: {tr.get('completion_rate', 0)*100:.0f}%")
        else:
            lines.append("**Completion Rates:** N/A")
        lines.append(f"**Issues Found:** {len(root_causes)}")

        for rc in root_causes[:5]:
            sev = self._get_severity(rc)
            text = self._get_field(rc, "root_cause")
            lines.append(f"- [{sev}] {text}")

        return "\n".join(lines)

    @staticmethod
    def format_target_summary(target_results: Dict[str, Any]) -> List[str]:
        if not target_results:
            return ["| Target | Completion | Score | Delta vs Control |", "|--------|------------|-------|------------------|", "| — | — | — | — |"]

        lines = ["| Target | Completion | Score | Delta vs Control |", "|--------|------------|-------|------------------|"]
        items = list(target_results.values())
        items.sort(key=lambda t: (0 if t.get("is_control") else 1, t.get("target_name") or t.get("url") or ""))
        for tr in items:
            name = tr.get("target_name") or tr.get("url") or tr.get("target_id", "Target")
            completion = f"{tr.get('completion_rate', 0)*100:.0f}%"
            score = (
                f"{tr.get('composite_score', 0):.0f}"
                if tr.get("composite_score") is not None
                else "—"
            )
            delta = tr.get("delta_vs_control")
            delta_display = f"{delta:+.1f}" if delta is not None else "—"
            lines.append(f"| {name} | {completion} | {score} | {delta_display} |")
        return lines

    @staticmethod
    def _get_severity(rc) -> str:
        if hasattr(rc, "severity"):
            return rc.severity
        if isinstance(rc, dict):
            return rc.get("severity", "P2")
        return "P2"

    @staticmethod
    def _get_field(rc, field: str) -> str:
        if hasattr(rc, field):
            return getattr(rc, field, "")
        if isinstance(rc, dict):
            return rc.get(field, "")
        return ""
