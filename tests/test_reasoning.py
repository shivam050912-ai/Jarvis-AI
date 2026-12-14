import unittest
from unittest.mock import Mock

from intelligence.reasoning import ReasoningEngine
from intelligence.reasoning_models import (
    ReasoningProblem,
    ReasoningEvidence,
)


class ReasoningEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = ReasoningEngine()

    def test_reason_with_rag_preserves_retrieved_evidence(self):
        rag = Mock()
        rag.retrieve.return_value = [
            {
                "source": "knowledge",
                "item": {
                    "id": 7,
                    "topic": "Python AI",
                    "summary": "Python is used in AI development.",
                },
                "score": 0.9,
            }
        ]

        result = self.engine.reason_with_rag(
            ReasoningProblem("Python AI development"),
            rag,
        )

        rag.retrieve.assert_called_once_with(
            "Python AI development", limit=5
        )
        self.assertEqual(len(result.relevant_evidence), 1)
        item = result.relevant_evidence[0]
        self.assertEqual(item.evidence_type, "retrieved")
        self.assertEqual(item.source_id, "knowledge:7")
        self.assertEqual(item.relevance_score, 0.9)
        self.assertIn("not been independently verified", result.text)

    def test_reason_with_rag_rejects_invalid_limit(self):
        rag = Mock()
        for limit in (0, -1, True, 1.5):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    self.engine.reason_with_rag(
                        ReasoningProblem("Python"),
                        rag,
                        limit=limit,
                    )
        rag.retrieve.assert_not_called()

    def test_identifies_relevant_evidence(self):
        result = self.engine.reason(
            ReasoningProblem("Python for AI development"),
            [ReasoningEvidence("Python is used in AI development.")],
        )
        self.assertEqual(result.uncertainty, "limited")
        self.assertEqual(len(result.steps), 2)

    def test_identifies_unrelated_evidence(self):
        result = self.engine.reason(
            ReasoningProblem("Python programming"),
            [ReasoningEvidence("Bananas contain potassium.")],
        )
        self.assertEqual(result.uncertainty, "high")
        self.assertIn("Insufficient", result.text)

    def test_single_shared_word_does_not_make_evidence_relevant(self):
        evidence = ReasoningEvidence(
            "Hello Seahorse is a Mexican alternative rock band."
        )
        result = self.engine.reason(
            ReasoningProblem("hello jarvis"), [evidence]
        )
        self.assertEqual(result.relevant_evidence, ())
        self.assertEqual(result.unrelated_evidence, (evidence,))
        self.assertEqual(result.uncertainty, "high")

    def test_preserves_assumptions(self):
        result = self.engine.reason(
            ReasoningProblem("Python for AI"),
            [
                ReasoningEvidence(
                    "Python is used in AI.",
                    "fact",
                ),
                ReasoningEvidence(
                    "The user knows Python programming for AI.",
                    "assumption",
                ),
            ],
        )
        self.assertEqual(len(result.assumptions), 1)
        self.assertEqual(result.uncertainty, "moderate")

    def test_preserves_unknowns(self):
        result = self.engine.reason(
            ReasoningProblem("Python for AI"),
            [
                ReasoningEvidence("Python is used in AI."),
                ReasoningEvidence(
                    "The user's Python AI experience is unknown.",
                    "unknown",
                ),
            ],
        )
        self.assertEqual(len(result.unknowns), 1)

    def test_ignores_unrelated_assumptions(self):
        result = self.engine.reason(
            ReasoningProblem("Python for AI"),
            [
                ReasoningEvidence("Python is used in AI."),
                ReasoningEvidence(
                    "Bananas grow in tropical regions.",
                    "assumption",
                ),
            ],
        )
        self.assertEqual(result.assumptions, ())
        self.assertEqual(result.uncertainty, "limited")

    def test_ignores_unrelated_unknowns(self):
        result = self.engine.reason(
            ReasoningProblem("Python for AI"),
            [
                ReasoningEvidence("Python is used in AI."),
                ReasoningEvidence(
                    "Banana production is unknown.",
                    "unknown",
                ),
            ],
        )
        self.assertEqual(result.unknowns, ())
        self.assertEqual(result.uncertainty, "limited")

    def test_returns_relevant_evidence(self):
        evidence = ReasoningEvidence("Python is used in AI.")
        result = self.engine.reason(
            ReasoningProblem("Python for AI"),
            [evidence],
        )
        self.assertEqual(result.relevant_evidence, (evidence,))
        self.assertEqual(result.unrelated_evidence, ())

    def test_returns_unrelated_evidence(self):
        evidence = ReasoningEvidence("Bananas contain potassium.")
        result = self.engine.reason(
            ReasoningProblem("Python for AI"),
            [evidence],
        )
        self.assertEqual(result.relevant_evidence, ())
        self.assertEqual(result.unrelated_evidence, (evidence,))

    def test_includes_research_conflicts(self):
        from types import SimpleNamespace

        conflict = SimpleNamespace(
            first_claim="Python is 10 years old.",
            second_claim="Python is 15 years old.",
        )

        class FakeAnalyzer:
            def analyze(self, report):
                return SimpleNamespace(
                    contradictions=(conflict,)
                )

        engine = ReasoningEngine(
            research_analyzer=FakeAnalyzer()
        )
        report = object()

        result = engine.reason(
            ReasoningProblem("Python history"),
            [ReasoningEvidence("Python is a programming language.")],
            research_report=report,
        )

        self.assertEqual(result.conflicts, (conflict,))

    def test_includes_logical_inference(self):
        result = self.engine.reason(
            ReasoningProblem("Will the road be wet?"),
            [
                ReasoningEvidence(
                    "If it rains then the road is wet.",
                    source_id="rule",
                ),
                ReasoningEvidence("It rains.", source_id="fact"),
            ],
        )

        inferred = [
            item for item in result.relevant_evidence
            if item.evidence_type == "inference"
        ]
        self.assertEqual(len(inferred), 1)
        self.assertEqual(inferred[0].text, "the road is wet")
        self.assertTrue(any(
            step.operation == "logical_inference"
            for step in result.steps
        ))

    def test_rejects_invalid_problem(self):
        with self.assertRaises(TypeError):
            self.engine.reason("Python", [])

    def test_rejects_invalid_evidence(self):
        with self.assertRaises(TypeError):
            self.engine.reason(
                ReasoningProblem("Python"),
                ["not evidence"],
            )

    def test_empty_evidence_is_insufficient(self):
        result = self.engine.reason(
            ReasoningProblem("Python for AI"),
            [],
        )
        self.assertEqual(result.uncertainty, "high")


if __name__ == "__main__":
    unittest.main()
