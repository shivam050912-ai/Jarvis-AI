import unittest

from intelligence.evidence_matcher import EvidenceMatcher, EvidenceMatch
from intelligence.verification import (
    SUPPORTS,
    CONTRADICTS,
    MENTIONS,
    UNCLEAR,
)


class EvidenceMatcherTests(unittest.TestCase):
    def setUp(self):
        self.matcher = EvidenceMatcher()

    def match(self, claim, text):
        return self.matcher.match(
            claim,
            {"id": 1, "text": text},
        )

    def test_exact_claim_supports(self):
        result = self.match(
            "Python stores values.",
            "Python stores values.",
        )
        self.assertEqual(result.stance, SUPPORTS)

    def test_additional_context_supports(self):
        result = self.match(
            "Python stores values.",
            "Python stores values in named variables.",
        )
        self.assertEqual(result.stance, SUPPORTS)

    def test_negation_difference_contradicts(self):
        result = self.match(
            "Python is interpreted.",
            "Python is not interpreted.",
        )
        self.assertEqual(result.stance, CONTRADICTS)

    def test_matching_negative_claim_supports(self):
        result = self.match(
            "Python is not interpreted.",
            "Python is not interpreted.",
        )
        self.assertEqual(result.stance, SUPPORTS)

    def test_never_negation_is_detected(self):
        result = self.match(
            "Python stores values.",
            "Python never stores values.",
        )
        self.assertEqual(result.stance, CONTRADICTS)

    def test_sometimes_qualifier_prevents_full_support(self):
        result = self.match(
            "Python stores values",
            "Python sometimes stores values",
        )
        self.assertEqual(result.stance, MENTIONS)

    def test_always_qualifier_limits_negative_support(self):
        result = self.match(
            "Python is not interpreted",
            "Python is not always interpreted",
        )
        self.assertEqual(result.stance, MENTIONS)

    def test_not_only_is_not_treated_as_contradiction(self):
        result = self.match(
            "Python is interpreted",
            "Python is not only interpreted",
        )
        self.assertEqual(result.stance, MENTIONS)

    def test_partial_overlap_is_mention(self):
        result = self.match(
            "Python stores values",
            "Python stores objects",
        )
        self.assertEqual(result.stance, MENTIONS)

    def test_low_overlap_is_unclear(self):
        result = self.match(
            "Python stores values",
            "Java compiles programs",
        )
        self.assertEqual(result.stance, UNCLEAR)

    def test_negation_is_preserved(self):
        positive = self.match(
            "Python stores values",
            "Python stores values",
        )
        negative = self.match(
            "Python stores values",
            "Python does not store values",
        )
        self.assertEqual(positive.stance, SUPPORTS)
        self.assertNotEqual(negative.stance, SUPPORTS)

    def test_returns_evidence_id_and_overlap(self):
        result = self.matcher.match(
            "Python stores values",
            {"id": 17, "text": "Python stores values"},
        )
        self.assertIsInstance(result, EvidenceMatch)
        self.assertEqual(result.evidence_id, 17)
        self.assertEqual(result.overlap, 1.0)

    def test_match_many(self):
        results = self.matcher.match_many(
            "Python stores values",
            [
                {"id": 1, "text": "Python stores values"},
                {"id": 2, "text": "Java compiles programs"},
            ],
        )
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].stance, SUPPORTS)
        self.assertEqual(results[1].stance, UNCLEAR)

    def test_rejects_invalid_evidence(self):
        with self.assertRaises(TypeError):
            self.matcher.match("Python stores values", None)

    def test_rejects_empty_evidence(self):
        with self.assertRaises(ValueError):
            self.match("Python stores values", "")

    def test_rejects_empty_claim(self):
        with self.assertRaises(ValueError):
            self.match("", "Python stores values")

    def test_rejects_invalid_evidence_id(self):
        with self.assertRaises(ValueError):
            self.matcher.match(
                "Python stores values",
                {"id": True, "text": "Python stores values"},
            )


if __name__ == "__main__":
    unittest.main()
