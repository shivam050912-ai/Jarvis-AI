import unittest
from types import SimpleNamespace

from intelligence.research_analysis import ResearchAnalyzer


def make_candidate(
    text,
    url,
    canonical=None,
):
    return SimpleNamespace(
        text=text,
        source_url=url,
        canonical_url=canonical or url,
    )


def make_source(document_id, candidates, url):
    ingestion = SimpleNamespace(
        document_id=document_id,
        processing=SimpleNamespace(candidates=tuple(candidates)),
    )
    return SimpleNamespace(ingestion_result=ingestion, url=url)


class ResearchAnalyzerTests(unittest.TestCase):
    def test_groups_exact_claims_across_distinct_pages(self):
        first = make_source(
            1,
            [make_candidate(
                "Python stores values.",
                "https://a.example/python",
            )],
            "https://a.example/python",
        )
        second = make_source(
            2,
            [make_candidate(
                "Python stores values.",
                "https://b.example/python",
            )],
            "https://b.example/python",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )

        self.assertEqual(result.candidate_count, 2)
        self.assertEqual(result.unique_claim_count, 1)
        self.assertEqual(result.repeated_claim_count, 1)

        claim = result.repeated_claims[0]
        self.assertEqual(claim.source_page_count, 2)
        self.assertEqual(claim.document_ids, (1, 2))
        self.assertEqual(claim.source_independence, "unknown")

    def test_same_page_does_not_count_as_multiple_pages(self):
        source = make_source(
            1,
            [
                make_candidate(
                    "Python stores values.",
                    "https://a.example/python",
                ),
                make_candidate(
                    "Python stores values.",
                    "https://a.example/python",
                ),
            ],
            "https://a.example/python",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(source,))
        )

        self.assertEqual(result.candidate_count, 2)
        self.assertEqual(result.unique_claim_count, 1)
        self.assertEqual(result.repeated_claim_count, 0)
        self.assertEqual(result.claims[0].occurrences, 2)

    def test_normalized_case_and_punctuation_are_grouped(self):
        first = make_source(
            1,
            [make_candidate(
                "Python stores values.",
                "https://a.example/python",
            )],
            "https://a.example/python",
        )
        second = make_source(
            2,
            [make_candidate(
                "python stores values",
                "https://b.example/python",
            )],
            "https://b.example/python",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )

        self.assertEqual(result.unique_claim_count, 1)
        self.assertEqual(result.repeated_claim_count, 1)

    def test_failed_source_is_ignored(self):
        failed = SimpleNamespace(ingestion_result=None)

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(failed,))
        )

        self.assertEqual(result.candidate_count, 0)
        self.assertEqual(result.unique_claim_count, 0)

    def test_explicit_negation_across_pages_is_detected(self):
        first = make_source(
            1,
            [make_candidate(
                "Python is interpreted.",
                "https://a.example/python",
            )],
            "https://a.example/python",
        )
        second = make_source(
            2,
            [make_candidate(
                "Python is not interpreted.",
                "https://b.example/python",
            )],
            "https://b.example/python",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )

        self.assertEqual(result.contradiction_count, 1)
        conflict = result.contradictions[0]
        self.assertEqual(
            conflict.source_independence, "unknown"
        )
        self.assertEqual(
            conflict.first_source_urls,
            ("https://a.example/python",),
        )
        self.assertEqual(
            conflict.second_source_urls,
            ("https://b.example/python",),
        )

    def test_qualifier_difference_is_not_a_contradiction(self):
        first = make_source(
            1,
            [make_candidate(
                "Python stores values.",
                "https://a.example/python",
            )],
            "https://a.example/python",
        )
        second = make_source(
            2,
            [make_candidate(
                "Python sometimes stores values.",
                "https://b.example/python",
            )],
            "https://b.example/python",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )

        self.assertEqual(result.contradiction_count, 0)

    def test_conflicting_numeric_values_are_detected(self):
        first = make_source(
            1,
            [make_candidate(
                "The device weighs 10 kg.",
                "https://a.example/device",
            )],
            "https://a.example/device",
        )
        second = make_source(
            2,
            [make_candidate(
                "The device weighs 12 kg.",
                "https://b.example/device",
            )],
            "https://b.example/device",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )

        self.assertEqual(result.contradiction_count, 1)
        self.assertIn(
            "numeric",
            result.contradictions[0].rationale.lower(),
        )

    def test_conflicting_years_are_detected(self):
        first = make_source(
            1,
            [make_candidate(
                "The company was founded in 1998.",
                "https://a.example/company",
            )],
            "https://a.example/company",
        )
        second = make_source(
            2,
            [make_candidate(
                "The company was founded in 2001.",
                "https://b.example/company",
            )],
            "https://b.example/company",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )

        self.assertEqual(result.contradiction_count, 1)

    def test_different_units_are_not_compared(self):
        first = make_source(
            1,
            [make_candidate(
                "The device weighs 10 kg.",
                "https://a.example/device",
            )],
            "https://a.example/device",
        )
        second = make_source(
            2,
            [make_candidate(
                "The device weighs 12 pounds.",
                "https://b.example/device",
            )],
            "https://b.example/device",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )

        self.assertEqual(result.contradiction_count, 0)

    def test_unrelated_numeric_statements_are_not_conflicts(self):
        first = make_source(
            1,
            [make_candidate(
                "Python supports 10 libraries.",
                "https://a.example/python",
            )],
            "https://a.example/python",
        )
        second = make_source(
            2,
            [make_candidate(
                "Python supports 20 frameworks.",
                "https://b.example/python",
            )],
            "https://b.example/python",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )

        self.assertEqual(result.contradiction_count, 0)

    def test_multiple_numeric_values_are_not_guessed(self):
        first = make_source(
            1,
            [make_candidate(
                "The device has 10 ports and 20 sensors.",
                "https://a.example/device",
            )],
            "https://a.example/device",
        )
        second = make_source(
            2,
            [make_candidate(
                "The device has 12 ports and 25 sensors.",
                "https://b.example/device",
            )],
            "https://b.example/device",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )

        self.assertEqual(result.contradiction_count, 0)

    def test_same_page_claims_are_not_cross_page_conflicts(self):
        source = make_source(
            1,
            [
                make_candidate(
                    "Python is interpreted.",
                    "https://a.example/python",
                ),
                make_candidate(
                    "Python is not interpreted.",
                    "https://a.example/python",
                ),
            ],
            "https://a.example/python",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(source,))
        )

        self.assertEqual(result.contradiction_count, 0)

    def test_different_claims_remain_separate(self):
        source = make_source(
            1,
            [
                make_candidate(
                    "Python stores values.",
                    "https://a.example/python",
                ),
                make_candidate(
                    "Python executes instructions.",
                    "https://a.example/python",
                ),
            ],
            "https://a.example/python",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(source,))
        )

        self.assertEqual(result.candidate_count, 2)
        self.assertEqual(result.unique_claim_count, 2)
        self.assertEqual(result.repeated_claim_count, 0)


    def test_conflicting_decimal_values_are_detected(self):
        first = make_source(
            1,
            [make_candidate(
                "The device weighs 10.5 kg.",
                "https://a.example/device",
            )],
            "https://a.example/device",
        )
        second = make_source(
            2,
            [make_candidate(
                "The device weighs 12.5 kg.",
                "https://b.example/device",
            )],
            "https://b.example/device",
        )
        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )
        self.assertEqual(result.contradiction_count, 1)

    def test_conflicting_comma_separated_values_are_detected(self):
        first = make_source(
            1,
            [make_candidate(
                "The population is 10,000 people.",
                "https://a.example/city",
            )],
            "https://a.example/city",
        )
        second = make_source(
            2,
            [make_candidate(
                "The population is 20,000 people.",
                "https://b.example/city",
            )],
            "https://b.example/city",
        )
        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )
        self.assertEqual(result.contradiction_count, 1)

    def test_identical_numeric_values_are_not_conflicts(self):
        first = make_source(
            1,
            [make_candidate(
                "The device weighs 10 kg.",
                "https://a.example/device",
            )],
            "https://a.example/device",
        )
        second = make_source(
            2,
            [make_candidate(
                "The device weighs 10 kg.",
                "https://b.example/device",
            )],
            "https://b.example/device",
        )
        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )
        self.assertEqual(result.contradiction_count, 0)

    def test_different_subjects_are_not_conflicts(self):
        first = make_source(
            1,
            [make_candidate(
                "The device weighs 10 kg.",
                "https://a.example/device",
            )],
            "https://a.example/device",
        )
        second = make_source(
            2,
            [make_candidate(
                "The vehicle weighs 12 kg.",
                "https://b.example/vehicle",
            )],
            "https://b.example/vehicle",
        )
        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )
        self.assertEqual(result.contradiction_count, 0)

    def test_conflicting_negative_numeric_values_are_detected(self):
        first = make_source(
            1,
            [make_candidate(
                "The temperature is -10 degrees.",
                "https://a.example/weather",
            )],
            "https://a.example/weather",
        )
        second = make_source(
            2,
            [make_candidate(
                "The temperature is -12 degrees.",
                "https://b.example/weather",
            )],
            "https://b.example/weather",
        )
        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )
        self.assertEqual(result.contradiction_count, 1)


    def test_negative_and_positive_values_are_distinct(self):
        first = make_source(
            1,
            [make_candidate(
                "The temperature is -10 degrees.",
                "https://a.example/weather",
            )],
            "https://a.example/weather",
        )
        second = make_source(
            2,
            [make_candidate(
                "The temperature is 10 degrees.",
                "https://b.example/weather",
            )],
            "https://b.example/weather",
        )
        result = ResearchAnalyzer().analyze(
            SimpleNamespace(sources=(first, second))
        )
        self.assertEqual(result.contradiction_count, 1)


    def test_numeric_conflict_preserves_provenance_and_unknown_independence(self):
        first_a = make_source(
            1,
            [make_candidate(
                "The device weighs 10 kg.",
                "https://a.example/device",
            )],
            "https://a.example/device",
        )
        first_b = make_source(
            2,
            [make_candidate(
                "The device weighs 10 kg.",
                "https://b.example/device",
            )],
            "https://b.example/device",
        )
        second_a = make_source(
            3,
            [make_candidate(
                "The device weighs 12 kg.",
                "https://c.example/device",
            )],
            "https://c.example/device",
        )
        second_b = make_source(
            4,
            [make_candidate(
                "The device weighs 12 kg.",
                "https://d.example/device",
            )],
            "https://d.example/device",
        )

        result = ResearchAnalyzer().analyze(
            SimpleNamespace(
                sources=(first_a, first_b, second_a, second_b)
            )
        )

        self.assertEqual(result.contradiction_count, 1)
        conflict = result.contradictions[0]
        self.assertEqual(
            conflict.first_source_urls,
            ("https://a.example/device", "https://b.example/device"),
        )
        self.assertEqual(
            conflict.second_source_urls,
            ("https://c.example/device", "https://d.example/device"),
        )
        self.assertEqual(conflict.source_independence, "unknown")


if __name__ == "__main__":
    unittest.main()
