import unittest

from intelligence.verification import (
    VerificationEngine,
    SUPPORTED,
    DISPUTED,
    UNSUPPORTED,
    INSUFFICIENT_EVIDENCE,
    SUPPORTS,
    CONTRADICTS,
)


class VerificationEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = VerificationEngine()

    def test_two_independent_supporting_groups(self):
        result = self.engine.verify([
            {"stance": SUPPORTS, "source_group": "publisher_a"},
            {"stance": SUPPORTS, "source_group": "publisher_b"},
        ])

        self.assertEqual(result.status, SUPPORTED)

    def test_same_source_group_is_not_independent(self):
        result = self.engine.verify([
            {"stance": SUPPORTS, "source_group": "publisher_a"},
            {"stance": SUPPORTS, "source_group": "publisher_a"},
        ])

        self.assertEqual(result.status, INSUFFICIENT_EVIDENCE)

    def test_whitespace_does_not_create_independent_groups(self):
        result = self.engine.verify([
            {"stance": SUPPORTS, "source_group": "publisher_a"},
            {"stance": SUPPORTS, "source_group": " publisher_a "},
        ])
        self.assertEqual(result.status, INSUFFICIENT_EVIDENCE)
        self.assertEqual(result.supporting_groups, ("publisher_a",))

    def test_unhashable_stance_is_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.verify([{"stance": [], "source_group": "a"}])

    def test_blank_source_group_is_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.verify([{"stance": SUPPORTS, "source_group": "  "}])

    def test_conflicting_independent_groups(self):
        result = self.engine.verify([
            {"stance": SUPPORTS, "source_group": "publisher_a"},
            {"stance": CONTRADICTS, "source_group": "publisher_b"},
        ])

        self.assertEqual(result.status, DISPUTED)

    def test_same_group_conflict_is_insufficient(self):
        result = self.engine.verify([
            {"stance": SUPPORTS, "source_group": "publisher_a"},
            {"stance": CONTRADICTS, "source_group": "publisher_a"},
        ])

        self.assertEqual(result.status, INSUFFICIENT_EVIDENCE)

    def test_complete_search_without_support(self):
        result = self.engine.verify([], search_complete=True)
        self.assertEqual(result.status, UNSUPPORTED)

    def test_complete_search_with_only_contradictory_evidence(self):
        result = self.engine.verify(
            [{"stance": CONTRADICTS, "source_group": "publisher_a"}],
            search_complete=True,
        )
        self.assertEqual(result.status, UNSUPPORTED)
        self.assertIn("contradictory evidence", result.rationale)
        self.assertEqual(
            result.contradicting_groups,
            ("publisher_a",),
        )

    def test_incomplete_search_with_only_contradictory_evidence(self):
        result = self.engine.verify(
            [{"stance": CONTRADICTS, "source_group": "publisher_a"}],
            search_complete=False,
        )
        self.assertEqual(result.status, INSUFFICIENT_EVIDENCE)

    def test_incomplete_search_without_support(self):
        result = self.engine.verify([])
        self.assertEqual(result.status, INSUFFICIENT_EVIDENCE)

    def test_unidentified_sources_do_not_count(self):
        result = self.engine.verify([
            {"stance": SUPPORTS},
            {"stance": SUPPORTS},
        ])

        self.assertEqual(result.status, INSUFFICIENT_EVIDENCE)

    def test_mentions_do_not_count_as_support(self):
        result = self.engine.verify([
            {"stance": "mentions", "source_group": "publisher_a"},
            {"stance": "mentions", "source_group": "publisher_b"},
        ])

        self.assertEqual(result.status, INSUFFICIENT_EVIDENCE)

    def test_invalid_stance_rejected(self):
        with self.assertRaises(ValueError):
            self.engine.verify([
                {"stance": "probably_true", "source_group": "a"}
            ])

    def test_invalid_evidence_rejected(self):
        with self.assertRaises(TypeError):
            self.engine.verify(["invalid"])

    def test_invalid_search_flag_rejected(self):
        with self.assertRaises(TypeError):
            self.engine.verify([], search_complete="yes")

    def test_result_preserves_evidence_count(self):
        result = self.engine.verify([
            {"stance": SUPPORTS, "source_group": "a"},
            {"stance": SUPPORTS, "source_group": "b"},
        ])

        self.assertEqual(result.evidence_count, 2)


if __name__ == "__main__":
    unittest.main()
