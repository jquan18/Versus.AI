"""
Structured evaluation metrics for test quality assessment.
Papers: User Simulation in Era of GenAI, Agent-EvalKit
"""
import logging
import math
from dataclasses import dataclass, asdict
from typing import List, Dict, Any, Optional

from backend.utils.supabase_client import get_supabase_client

logger = logging.getLogger(__name__)


@dataclass
class EvaluationMetrics:
    """5 quantitative metrics for test quality."""
    completion_rate: float
    issue_detection_rate: float
    behavioral_diversity: float
    metric_consistency: float
    persona_distinctiveness: float


class EvaluationEngine:
    """Computes structured evaluation metrics after test completion."""

    def __init__(self):
        self._supabase = get_supabase_client()

    async def evaluate(
        self,
        test_id: str,
        agent_results: List[Dict[str, Any]],
        test_config: Any,
        user_id: Optional[str] = None,
    ) -> EvaluationMetrics:
        """Compute all 5 metrics and store in Supabase.

        Args:
            test_id: Test run identifier
            agent_results: List of agent result dicts from PersonaAgent.run()
            test_config: TestConfig object with max_steps etc.

        Returns:
            EvaluationMetrics with all 5 scores
        """
        completion = self._compute_completion_rate(agent_results)
        issue_rate = self._compute_issue_detection_rate(agent_results)
        diversity = self._compute_behavioral_diversity(agent_results)
        consistency = self._compute_metric_consistency(agent_results)
        distinctiveness = self._compute_persona_distinctiveness(agent_results)

        metrics = EvaluationMetrics(
            completion_rate=completion,
            issue_detection_rate=issue_rate,
            behavioral_diversity=diversity,
            metric_consistency=consistency,
            persona_distinctiveness=distinctiveness,
        )

        # Store in Supabase
        try:
            upsert_data = {
                "test_id": test_id,
                "completion_rate": metrics.completion_rate,
                "issue_detection_rate": metrics.issue_detection_rate,
                "behavioral_diversity": metrics.behavioral_diversity,
                "metric_consistency": metrics.metric_consistency,
                "persona_distinctiveness": metrics.persona_distinctiveness,
                "metrics_json": asdict(metrics),
            }
            if user_id:
                upsert_data["user_id"] = user_id
            self._supabase.table("evaluation_results").upsert(
                upsert_data, on_conflict="test_id"
            ).execute()
        except Exception as e:
            logger.warning(f"Failed to store evaluation results: {e}")

        return metrics

    @staticmethod
    def compute_composite_score(
        results: List[Dict[str, Any]],
        personas: List[Any],
    ) -> float:
        """Compute a composite UX quality score (0-100) for a set of agent results.

        The model emphasizes completion, then differentiates non-completions by
        progress, frustration pressure, issue load, and completion verification.

        Args:
            results: Agent result dicts for a single site.
            personas: Persona objects for max_steps/quit_threshold lookup.

        Returns:
            Score from 0.0 to 100.0 (0.0 if no results).
        """
        if not results:
            return 0.0

        persona_lookup = {p.name: p for p in personas} if personas else {}

        agent_scores = []
        for r in results:
            persona = persona_lookup.get(r.get("persona", ""))

            max_steps = 25
            quit_threshold = 8
            if persona:
                max_steps = getattr(persona.browser_config, "max_steps", 25) or 25
                quit_threshold = getattr(persona, "quit_threshold", 8) or 8

            steps_taken = max(float(r.get("steps_taken", 0) or 0), 0.0)
            final_metric = max(float(r.get("final_metric_value", 0) or 0), 0.0)
            completed = r.get("completed", False)
            issues_count = len(r.get("issues_detected", []) or [])

            progress_ratio = min(steps_taken / max(float(max_steps), 1.0), 1.0)
            frustration_ratio = min(final_metric / max(float(quit_threshold), 1.0), 1.0)
            composure_ratio = 1.0 - frustration_ratio

            # Exponential decay avoids hard saturation and keeps "bad vs very bad"
            # runs separable.
            issue_quality = math.exp(-issues_count / 4.0)

            completion_verification = r.get("completion_verification") or {}
            cv_state = str(completion_verification.get("final_state", "")).upper()
            try:
                cv_confidence = float(completion_verification.get("confidence", 0.0) or 0.0)
            except (TypeError, ValueError):
                cv_confidence = 0.0
            cv_confidence = max(0.0, min(cv_confidence, 1.0))

            if completed:
                # Completed runs remain in high band but still account for quality.
                score = (
                    80.0
                    + progress_ratio * 5.0
                    + composure_ratio * 5.0
                    + issue_quality * 10.0
                )

                # If verification indicates the completion is dubious, down-rank.
                if cv_state == "PARTIAL":
                    score -= 8.0 * max(cv_confidence, 0.5)
                elif cv_state == "BLOCKED":
                    score -= 15.0 * max(cv_confidence, 0.5)
                elif cv_state == "ERROR":
                    score -= 20.0 * max(cv_confidence, 0.5)

                score = max(0.0, min(score, 100.0))
                agent_scores.append(score)
                continue

            # Incomplete runs are scored in low-mid band with visible separation.
            score = (
                progress_ratio * 30.0
                + composure_ratio * 25.0
                + issue_quality * 20.0
            )

            if r.get("quit_reason"):
                score -= 8.0
            if r.get("error"):
                score -= 12.0

            # Completion-verification signal can raise/lower confidence in progress.
            if cv_state == "SUCCESS":
                score += 15.0 * max(cv_confidence, 0.5)
            elif cv_state == "PARTIAL":
                score += 8.0 * max(cv_confidence, 0.5)
            elif cv_state == "BLOCKED":
                score -= 8.0 * max(cv_confidence, 0.5)
            elif cv_state == "ERROR":
                score -= 12.0 * max(cv_confidence, 0.5)

            # Keep incomplete results below completed baseline.
            score = max(0.0, min(score, 79.0))
            agent_scores.append(score)

        return round(sum(agent_scores) / len(agent_scores), 1)

    def evaluate_for_site(self, site_results: List[Dict[str, Any]]) -> EvaluationMetrics:
        """Compute the 5 evaluation metrics for results from a single site.

        Does NOT persist to Supabase (the combined evaluation handles that).
        """
        return EvaluationMetrics(
            completion_rate=self._compute_completion_rate(site_results),
            issue_detection_rate=self._compute_issue_detection_rate(site_results),
            behavioral_diversity=self._compute_behavioral_diversity(site_results),
            metric_consistency=self._compute_metric_consistency(site_results),
            persona_distinctiveness=self._compute_persona_distinctiveness(site_results),
        )

    def _compute_completion_rate(self, results: List[Dict]) -> float:
        """Fraction of agents that completed without quitting."""
        if not results:
            return 0.0
        completed = sum(1 for r in results if r.get("completed", False))
        return completed / len(results)

    def _compute_issue_detection_rate(self, results: List[Dict]) -> float:
        """Unique issues found per total steps taken."""
        total_steps = sum(r.get("steps_taken", 0) for r in results)
        if total_steps == 0:
            return 0.0

        # Collect all unique issues
        all_issues = set()
        for r in results:
            for issue in r.get("issues_detected", []):
                all_issues.add(issue.lower().strip())

        return len(all_issues) / total_steps

    def _compute_behavioral_diversity(self, results: List[Dict]) -> float:
        """Average pairwise Jaccard distance of action sequences.

        0 = all agents did identical actions, 1 = completely different.
        """
        try:
            from scipy.spatial.distance import jaccard
        except ImportError:
            logger.warning("scipy not available, behavioral_diversity=0.0")
            return 0.0

        # Extract action sequences per agent
        action_sets = []
        for r in results:
            actions = set()
            for entry in r.get("thought_history", []):
                if isinstance(entry, dict) and entry.get("action"):
                    actions.add(entry["action"])
            action_sets.append(actions)

        if len(action_sets) < 2:
            return 0.0

        # Build universe of all actions
        universe = set()
        for s in action_sets:
            universe.update(s)

        if not universe:
            return 0.0

        # Convert to binary vectors
        universe_list = sorted(universe)
        vectors = []
        for s in action_sets:
            vec = [1 if a in s else 0 for a in universe_list]
            vectors.append(vec)

        # Pairwise Jaccard distances
        distances = []
        for i in range(len(vectors)):
            for j in range(i + 1, len(vectors)):
                try:
                    # jaccard() returns NaN for all-zero vectors
                    if any(vectors[i]) or any(vectors[j]):
                        d = jaccard(vectors[i], vectors[j])
                        if not math.isnan(d):
                            distances.append(d)
                    else:
                        distances.append(0.0)  # Both empty = identical
                except Exception:
                    pass

        return sum(distances) / len(distances) if distances else 0.0

    def _compute_metric_consistency(self, results: List[Dict]) -> float:
        """Spearman correlation between metric trajectory and URL-change events.

        High positive = metric increases when page quality issues appear.
        Requires at least 8 data points per agent for meaningful correlation;
        short tests get a confidence-weighted discount.
        """
        try:
            from scipy.stats import spearmanr
        except ImportError:
            logger.warning("scipy not available, metric_consistency=0.0")
            return 0.0

        MIN_STEPS_FULL_CONFIDENCE = 8

        correlations = []
        for r in results:
            history = r.get("thought_history", [])
            if len(history) < 4:
                continue

            # Build metric trajectory
            metrics = []
            url_changes = []
            prev_url = None

            for entry in history:
                if not isinstance(entry, dict):
                    continue
                metrics.append(entry.get("metric_value", 0))
                current_url = entry.get("current_url", "")
                url_changes.append(1 if current_url != prev_url else 0)
                prev_url = current_url

            if len(metrics) < 4:
                continue

            # Need at least 2 distinct URLs for meaningful correlation
            if sum(url_changes) < 2:
                continue

            try:
                corr, _ = spearmanr(metrics, url_changes)
                if not math.isnan(corr):
                    # Confidence discount for short tests
                    confidence = min(len(metrics) / MIN_STEPS_FULL_CONFIDENCE, 1.0)
                    correlations.append(abs(corr) * confidence)
            except Exception:
                pass

        return sum(correlations) / len(correlations) if correlations else 0.0

    def _compute_persona_distinctiveness(self, results: List[Dict]) -> float:
        """Cosine distance between issue-type frequency vectors per agent.

        Higher = more distinct issue profiles between personas.
        Note: Low scores are expected when all agents share the same persona/archetype.
        """
        # Check if all agents share the same archetype — low distinctiveness is expected
        archetypes = set(r.get("archetype", "") for r in results if r.get("archetype"))
        if len(archetypes) == 1:
            logger.info(
                f"All agents share archetype '{archetypes.pop()}'; "
                "persona_distinctiveness will be low by design"
            )
        try:
            import numpy as np
        except ImportError:
            logger.warning("numpy not available, persona_distinctiveness=0.0")
            return 0.0

        # Build issue-type frequency vectors
        # Categorize issues by keyword
        categories = ["text", "contrast", "load", "slow", "field", "form",
                      "security", "privacy", "tracker", "https", "navigation",
                      "button", "image", "heading", "visual"]

        vectors = []
        for r in results:
            issues = r.get("issues_detected", [])
            freq = [0.0] * len(categories)
            for issue in issues:
                issue_lower = issue.lower()
                for i, cat in enumerate(categories):
                    if cat in issue_lower:
                        freq[i] += 1
            # Normalize
            total = sum(freq)
            if total > 0:
                freq = [f / total for f in freq]
            vectors.append(freq)

        if len(vectors) < 2:
            return 0.0

        # Pairwise cosine distances
        distances = []
        for i in range(len(vectors)):
            for j in range(i + 1, len(vectors)):
                a = np.array(vectors[i])
                b = np.array(vectors[j])
                dot = np.dot(a, b)
                norm_a = np.linalg.norm(a)
                norm_b = np.linalg.norm(b)
                if norm_a > 0 and norm_b > 0:
                    cosine_sim = dot / (norm_a * norm_b)
                    distances.append(1.0 - cosine_sim)
                else:
                    distances.append(1.0)

        return sum(distances) / len(distances) if distances else 0.0

    async def get_evaluation(self, test_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve stored evaluation results."""
        try:
            result = self._supabase.table("evaluation_results") \
                .select("*") \
                .eq("test_id", test_id) \
                .execute()
            if result.data:
                return result.data[0]
        except Exception as e:
            logger.warning(f"Failed to retrieve evaluation: {e}")
        return None
