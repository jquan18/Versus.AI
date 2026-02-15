import unittest
from types import SimpleNamespace

from backend.utils.evaluation import EvaluationEngine


def _persona(name: str = "Margaret", max_steps: int = 25, quit_threshold: int = 8):
    return SimpleNamespace(
        name=name,
        browser_config=SimpleNamespace(max_steps=max_steps),
        quit_threshold=quit_threshold,
    )


class CompositeScoreTests(unittest.TestCase):
    def test_composite_score_heavily_penalizes_severe_incomplete_runs(self):
        personas = [_persona()]
        results = [
            {
                "persona": "Margaret",
                "completed": False,
                "steps_taken": 5,
                "final_metric_value": 8,
                "issues_detected": [f"issue-{i}" for i in range(10)],
                "quit_reason": "Exceeded step budget",
            }
        ]

        score = EvaluationEngine.compute_composite_score(results, personas)

        # Severe non-completion with high frustration and many issues should be near-bottom.
        self.assertLessEqual(score, 8.0)

    def test_composite_score_rewards_partial_completion_verification_signal(self):
        personas = [_persona()]
        base_result = {
            "persona": "Margaret",
            "completed": False,
            "steps_taken": 12,
            "final_metric_value": 5,
            "issues_detected": ["small text", "missing labels"],
            "quit_reason": "Exceeded step budget",
        }

        without_partial = EvaluationEngine.compute_composite_score([base_result], personas)
        with_partial = EvaluationEngine.compute_composite_score(
            [
                {
                    **base_result,
                    "completion_verification": {
                        "final_state": "PARTIAL",
                        "confidence": 0.9,
                    },
                }
            ],
            personas,
        )

        self.assertGreaterEqual(with_partial, without_partial + 5.0)


if __name__ == "__main__":
    unittest.main()
