import unittest

from intelligence.reasoning_models import (
    ReasoningProblem,
    ReasoningEvidence,
    ReasoningStep,
    ReasoningConclusion,
)


class ReasoningModelTests(unittest.TestCase):
    def test_problem_defaults(self):
        item = ReasoningProblem("What should I learn?")
        self.assertEqual(item.constraints, ())
        self.assertEqual(item.objective, "")

    def test_evidence_defaults(self):
        item = ReasoningEvidence("Python is popular.")
        self.assertEqual(item.evidence_type, "fact")

    def test_evidence_accepts_valid_types(self):
        for kind in ("fact", "assumption", "unknown", "inference", "retrieved"):
            self.assertEqual(
                ReasoningEvidence("Example", kind).evidence_type,
                kind,
            )

    def test_retrieved_evidence_preserves_source_and_score(self):
        item = ReasoningEvidence(
            "Python is popular.",
            evidence_type="retrieved",
            source="rag:knowledge",
            source_id="knowledge:1",
            relevance_score=0.85,
        )
        self.assertEqual(item.source, "rag:knowledge")
        self.assertEqual(item.source_id, "knowledge:1")
        self.assertEqual(item.relevance_score, 0.85)

    def test_evidence_rejects_invalid_relevance_score(self):
        for score in (-0.1, 1.1, True, float("inf")):
            with self.subTest(score=score):
                with self.assertRaises(ValueError):
                    ReasoningEvidence("Example", relevance_score=score)

    def test_evidence_rejects_empty_text(self):
        with self.assertRaises(ValueError):
            ReasoningEvidence(" ")

    def test_evidence_rejects_invalid_type(self):
        with self.assertRaises(ValueError):
            ReasoningEvidence("Example", "guess")

    def test_step_defaults(self):
        item = ReasoningStep("compare", "Compare evidence.")
        self.assertEqual(item.evidence_ids, ())

    def test_conclusion_defaults(self):
        item = ReasoningConclusion("Choose Python.", "Relevant to AI.")
        self.assertEqual(item.uncertainty, "unknown")
        self.assertEqual(item.assumptions, ())
        self.assertEqual(item.unknowns, ())
        self.assertEqual(item.steps, ())


if __name__ == "__main__":
    unittest.main()
