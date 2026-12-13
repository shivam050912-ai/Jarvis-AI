import unittest

from intelligence.logical_inference import LogicalInferenceEngine
from intelligence.reasoning_models import ReasoningEvidence


class LogicalInferenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = LogicalInferenceEngine()

    def test_modus_ponens(self):
        result = self.engine.infer([
            ReasoningEvidence(
                "If it rains then the road is wet.",
                source_id="rule",
            ),
            ReasoningEvidence("It rains.", source_id="fact"),
        ])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].conclusion, "the road is wet")
        self.assertEqual(result[0].premise_ids, ("rule", "fact"))

    def test_missing_condition_produces_no_inference(self):
        result = self.engine.infer([
            ReasoningEvidence("If it rains then the road is wet."),
            ReasoningEvidence("The sky is cloudy."),
        ])
        self.assertEqual(result, ())

    def test_assumptions_are_not_facts(self):
        result = self.engine.infer([
            ReasoningEvidence(
                "If it rains then the road is wet.",
                source_id="rule",
            ),
            ReasoningEvidence(
                "It rains.",
                evidence_type="assumption",
            ),
        ])
        self.assertEqual(result, ())

    def test_chained_inference_preserves_premises(self):
        result = self.engine.infer([
            ReasoningEvidence(
                "If A then B.",
                source_id="rule_ab",
            ),
            ReasoningEvidence(
                "If B then C.",
                source_id="rule_bc",
            ),
            ReasoningEvidence("A.", source_id="fact_a"),
        ])

        self.assertEqual(
            [item.conclusion for item in result],
            ["b", "c"],
        )
        self.assertEqual(
            result[1].premise_ids,
            ("rule_bc", "rule_ab", "fact_a"),
        )

    def test_retrieved_evidence_cannot_trigger_inference(self):
        result = self.engine.infer([
            ReasoningEvidence(
                "If A then B.",
                evidence_type="retrieved",
                source_id="retrieved_rule",
            ),
            ReasoningEvidence("A.", evidence_type="retrieved"),
        ])
        self.assertEqual(result, ())

    def test_duplicate_conclusions_are_avoided(self):
        result = self.engine.infer([
            ReasoningEvidence("If it rains then the road is wet."),
            ReasoningEvidence("It rains."),
            ReasoningEvidence("It rains."),
        ])
        self.assertEqual(len(result), 1)

    def test_malformed_rules_are_ignored(self):
        result = self.engine.infer([
            ReasoningEvidence("If A then ."),
            ReasoningEvidence("If  then B."),
            ReasoningEvidence("A."),
        ])
        self.assertEqual(result, ())


if __name__ == "__main__":
    unittest.main()
