import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from orchestrator.psychology.bias import BiasFlag
from orchestrator.psychology.recommendations import generate_recommendations
from orchestrator.psychology.score import PsychologyScore, compute_psychology_score
from orchestrator.behaviour import BehaviourStore
from orchestrator.service import orchestrate_prompt


class PsychologyScoreTests(unittest.TestCase):

    def test_positive_sentiment_with_clean_behaviour_scores_high(self) -> None:
        score = compute_psychology_score(
            sentiment_score=0.8,
            behaviour_profile={
                "prompts_total": 10,
                "executions_total": 3,
                "executions_failed": 0,
            },
            bias_flags=[],
        )
        self.assertGreaterEqual(score.score, 70)
        self.assertEqual(score.level, "STABLE")

    def test_negative_sentiment_and_biases_drop_score(self) -> None:
        score = compute_psychology_score(
            sentiment_score=-0.7,
            behaviour_profile={
                "prompts_total": 8,
                "executions_total": 7,
                "executions_failed": 4,
            },
            bias_flags=[
                BiasFlag(bias="REVENGE_TRADING", severity="MEDIUM", rationale=""),
                BiasFlag(bias="EMOTIONAL_DISTRESS", severity="HIGH", rationale=""),
            ],
        )
        self.assertLessEqual(score.score, 40)
        self.assertEqual(score.level, "CRITICAL")

    def test_score_is_clamped_between_zero_and_hundred(self) -> None:
        score = compute_psychology_score(
            sentiment_score=1.0,
            behaviour_profile={
                "prompts_total": 100,
                "executions_total": 1,
                "executions_failed": 0,
            },
            bias_flags=[],
        )
        self.assertGreaterEqual(score.score, 0)
        self.assertLessEqual(score.score, 100)


class PsychologyRecommendationTests(unittest.TestCase):

    def test_critical_score_triggers_cooldown(self) -> None:
        score = PsychologyScore(score=32, level="CRITICAL", factors=[])
        flags = [
            BiasFlag(bias="REVENGE_TRADING", severity="MEDIUM", rationale=""),
        ]

        recommendations = generate_recommendations(
            score=score,
            bias_flags=flags,
            behaviour_profile={
                "prompts_total": 10,
                "executions_total": 10,
            },
        )

        types = {rec.type for rec in recommendations}
        cooldowns = [rec.cooldown_minutes for rec in recommendations if rec.cooldown_minutes]

        self.assertIn("COOLDOWN", types)
        self.assertTrue(any(minutes >= 60 for minutes in cooldowns))

    def test_caution_without_bias_prompts_reflection(self) -> None:
        score = PsychologyScore(score=55, level="CAUTION", factors=[])

        recommendations = generate_recommendations(
            score=score,
            bias_flags=[],
            behaviour_profile={
                "prompts_total": 4,
                "executions_total": 1,
            },
        )

        self.assertTrue(recommendations)
        self.assertEqual(recommendations[0].type, "REFLECTION")


class PsychologyCooldownTests(unittest.TestCase):

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        self.store = BehaviourStore(Path(self._tmpdir.name) / "behaviour.sqlite")
        self.addCleanup(self.store.close)

    def test_active_cooldown_blocks_execution(self) -> None:
        self.store.upsert_cooldown(user_id="user-1", minutes=30, reason="Pause")

        with patch("orchestrator.service.BehaviourStore.from_env", return_value=self.store), \
                patch("orchestrator.service.interpret_prompt", return_value=SimpleNamespace(
                    intent="TestIntent",
                    confidence=1.0,
                    entities={},
                    clarifications=[],
                )), \
                patch("orchestrator.service.build_plan", return_value=SimpleNamespace(
                    plan_id="plan-1",
                    jobs=[],
                    post_processors=[],
                )), \
                patch("orchestrator.service.attach_market_pulse"), \
                patch("orchestrator.service.write_audit_entry"), \
                patch("orchestrator.service.classify_sentiment", return_value=SimpleNamespace(
                    score=-0.4,
                    label="NEGATIVE",
                )), \
                patch("orchestrator.service.detect_biases", return_value=[]), \
                patch("orchestrator.service.generate_recommendations", return_value=[]), \
                patch("orchestrator.service.execute_plan", side_effect=AssertionError("should not execute")):
            envelope = orchestrate_prompt("test message", user_id="user-1", execute=True)

        self.assertEqual(envelope["execution"]["status"], "BLOCKED_COOLDOWN")
        self.assertIn("warnings", envelope)
        self.assertIn("Psychology cooldown", " ".join(envelope["warnings"]))
        cooldown_info = envelope["artifacts"]["psychology"]["cooldown"]
        self.assertEqual(cooldown_info["reason"], "Pause")

    def test_override_clears_and_allows_execution(self) -> None:
        self.store.upsert_cooldown(user_id="user-2", minutes=30, reason="Pause")

        fake_execution = {
            "status": "DONE",
            "jobs": [],
            "post_processors": [],
        }

        with patch("orchestrator.service.BehaviourStore.from_env", return_value=self.store), \
                patch("orchestrator.service.interpret_prompt", return_value=SimpleNamespace(
                    intent="TestIntent",
                    confidence=1.0,
                    entities={},
                    clarifications=[],
                )), \
                patch("orchestrator.service.build_plan", return_value=SimpleNamespace(
                    plan_id="plan-1",
                    jobs=[],
                    post_processors=[],
                )), \
                patch("orchestrator.service.attach_market_pulse"), \
                patch("orchestrator.service.write_audit_entry"), \
                patch("orchestrator.service.classify_sentiment", return_value=SimpleNamespace(
                    score=0.2,
                    label="NEUTRAL",
                )), \
                patch("orchestrator.service.detect_biases", return_value=[]), \
                patch("orchestrator.service.generate_recommendations", return_value=[]), \
                patch("orchestrator.service.execute_plan", return_value=fake_execution):
            envelope = orchestrate_prompt("override", user_id="user-2", execute=True, override_cooldown=True)

        self.assertEqual(envelope["execution"]["status"], "DONE")
        self.assertTrue(envelope["metadata"]["psychology"]["cooldown"]["override_used"])
        self.assertIsNone(self.store.get_active_cooldown("user-2"))


if __name__ == "__main__":
    unittest.main()
