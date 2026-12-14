import unittest

from tools.search.base import SearchResult
from tools.search.quality import SearchQuality


class SearchQualityTests(unittest.TestCase):
    def setUp(self):
        self.quality = SearchQuality()

    def test_accepts_http_and_https(self):
        self.assertTrue(
            self.quality.validate_url("https://example.com/page")
        )
        self.assertTrue(
            self.quality.validate_url("http://example.com")
        )

    def test_rejects_unsafe_schemes(self):
        for url in (
            "javascript:alert(1)",
            "file:///etc/passwd",
            "ftp://example.com",
            "data:text/plain,hello",
            "//example.com/path",
        ):
            with self.subTest(url=url):
                self.assertFalse(self.quality.validate_url(url))

    def test_rejects_missing_host(self):
        self.assertFalse(self.quality.validate_url("https:///page"))
        self.assertFalse(self.quality.validate_url("https://"))

    def test_rejects_credentials(self):
        self.assertFalse(
            self.quality.validate_url(
                "https://user:pass@example.com"
            )
        )

    def test_normalizes_url(self):
        self.assertEqual(
            self.quality.normalize_url(
                "HTTPS://Example.COM:443/python/"
            ),
            "https://example.com/python"
        )

    def test_removes_fragment(self):
        self.assertEqual(
            self.quality.normalize_url(
                "https://example.com/page#section"
            ),
            "https://example.com/page"
        )

    def test_invalid_url_normalizes_to_none(self):
        self.assertIsNone(
            self.quality.normalize_url("javascript:alert(1)")
        )

    def test_relevance_score(self):
        score = self.quality.score(
            "human memory",
            "Human memory stores and retrieves information"
        )
        self.assertGreater(score, 0)

    def test_unrelated_text_scores_zero(self):
        self.assertEqual(
            self.quality.score("human memory", "weather forecast"),
            0.0
        )

    def test_empty_query_scores_zero(self):
        self.assertEqual(
            self.quality.score("", "human memory"),
            0.0
        )

    def test_evaluate_returns_quality_metadata(self):
        result = SearchResult(
            "Human memory",
            "https://example.com/memory",
            "How human memory stores information",
            "test"
        )
        evaluation = self.quality.evaluate("human memory", result)

        self.assertTrue(evaluation["valid_url"])
        self.assertTrue(evaluation["relevant"])
        self.assertGreater(evaluation["relevance"], 0)
        self.assertEqual(
            evaluation["normalized_url"],
            "https://example.com/memory"
        )

    def test_rejects_opponent_result_for_exponent_query(self):
        result = SearchResult(
            "A downed opponent in combat",
            "https://example.com/opponent",
            "A downed opponent is a combatant on the ground.",
            "test",
        )
        evaluation = self.quality.evaluate("exponent", result)
        self.assertFalse(evaluation["relevant"])
        self.assertEqual(evaluation["relevance"], 0.0)

    def test_rejects_result_that_only_matches_one_of_two_subject_terms(self):
        result = SearchResult(
            "Python language",
            "https://example.com/python",
            "A Python language overview.",
            "test",
        )
        self.assertFalse(
            self.quality.evaluate("Python programming", result)["relevant"]
        )

    def test_invalid_url_is_not_relevant(self):
        result = SearchResult(
            "Human memory",
            "javascript:alert(1)"
        )
        evaluation = self.quality.evaluate("human memory", result)
        self.assertFalse(evaluation["valid_url"])
        self.assertFalse(evaluation["relevant"])

    def test_custom_threshold(self):
        quality = SearchQuality(min_score=0.9)
        result = SearchResult(
            "Human memory",
            "https://example.com"
        )
        self.assertFalse(
            quality.evaluate("human memory", result)["relevant"]
        )


    def test_rejects_incidental_building_word_in_javascript_closures_page(self):
        result = SearchResult(
            "Closures in JavaScript Explained with Examples",
            "https://example.com/closures",
            "Unlike many other languages, JavaScript does not have a mechanism for building medium to large programs.",
        )
        self.assertFalse(
            self.quality.evaluate("highest building of world", result)["relevant"]
        )

    def test_rejects_state_capital_list_for_india_national_capital(self):
        result = SearchResult(
            "List of state and union territory capitals in India",
            "https://example.com/capitals",
            "India has states and union territories with their own capitals.",
        )
        self.assertFalse(
            self.quality.evaluate("capital of India", result)["relevant"]
        )


    def test_requires_actual_page_body_evidence_before_ingestion(self):
        evaluation = self.quality.evaluate_text(
            "exponent",
            "Exponent",
            "A page about the word exponent.",
            "A downed opponent is a combatant on the ground.",
            require_body_evidence=True,
        )
        self.assertFalse(evaluation["relevant"])
        self.assertEqual(evaluation["body_score"], 0.0)

    def test_accepts_matching_page_body_evidence(self):
        evaluation = self.quality.evaluate_text(
            "photosynthesis",
            "Photosynthesis",
            "Photosynthesis is a process used by plants.",
            "Photosynthesis is the process by which plants convert light energy into chemical energy.",
            require_body_evidence=True,
        )
        self.assertTrue(evaluation["relevant"])

    def test_accepts_person_snippet_when_body_confirms_name_component(self):
        evaluation = self.quality.evaluate_text(
            "Albert Einstein",
            "Albert Einstein - Biography",
            "Albert Einstein was a theoretical physicist who developed the theory of relativity.",
            "Einstein worked on the theory of relativity.",
            require_body_evidence=True,
        )
        self.assertTrue(evaluation["relevant"])

    def test_rejects_person_snippet_without_any_body_confirmation(self):
        evaluation = self.quality.evaluate_text(
            "Albert Einstein",
            "Albert Einstein - Biography",
            "Albert Einstein was a theoretical physicist who developed the theory of relativity.",
            "This page discusses twentieth-century science.",
            require_body_evidence=True,
        )
        self.assertFalse(evaluation["relevant"])

    def test_accepts_complete_topic_in_snippet_even_when_title_is_short(self):
        result = SearchResult(
            "JavaScript - Wikipedia",
            "https://example.com/javascript",
            "JavaScript is a programming language used on the web.",
        )
        self.assertTrue(
            self.quality.evaluate("JavaScript programming language", result)["relevant"]
        )

    def test_rejects_rowhammer_js_for_javascript_language_question(self):
        result = SearchResult(
            "Rowhammer.js Is the Most Ingenious Hack",
            "https://example.com/rowhammer",
            "Rowhammer.js is an ingenious hack.",
        )
        self.assertFalse(
            self.quality.evaluate("JavaScript programming language", result)["relevant"]
        )


    def test_does_not_apply_topic_specific_nasa_tv_exclusion(self):
        result = SearchResult(
            "NASA TV",
            "https://example.com/nasa-tv",
            "NASA TV broadcasts a video channel.",
        )
        self.assertTrue(
            self.quality.evaluate("what is NASA", result)["relevant"]
        )

    def test_accepts_direct_new_delhi_capital_evidence(self):
        result = SearchResult(
            "Capital of India",
            "https://example.com/india-capital",
            "New Delhi is the capital of India.",
        )
        self.assertTrue(
            self.quality.evaluate("capital of India", result)["relevant"]
        )

    def test_invalid_threshold_rejected(self):
        with self.assertRaises(ValueError):
            SearchQuality(min_score=1.1)


    def test_rejects_malformed_and_out_of_range_ports(self):
        quality = SearchQuality()
        for url in (
            "https://example.com:bad",
            "https://example.com:99999",
            "https://example.com:0",
        ):
            with self.subTest(url=url):
                self.assertFalse(quality.validate_url(url))
                self.assertIsNone(quality.normalize_url(url))


if __name__ == "__main__":
    unittest.main()

    def test_enforces_site_and_intitle_operators(self):
        result = SearchResult(
            "Climate change report",
            "https://climate.example.gov.in/report",
            "A report about climate change impacts and adaptation.",
        )
        query = 'site:gov.in intitle:"climate change" climate change'
        self.assertTrue(self.quality.evaluate(query, result)["relevant"])

    def test_rejects_result_outside_site_operator(self):
        result = SearchResult(
            "Climate change report",
            "https://example.com/report",
            "A report about climate change impacts and adaptation.",
        )
        evaluation = self.quality.evaluate("site:gov.in climate change", result)
        self.assertFalse(evaluation["relevant"])
        self.assertIn("site", evaluation["operator_failures"])

    def test_enforces_negative_query_terms(self):
        result = SearchResult(
            "Climate change and jobs report",
            "https://example.gov.in/report",
            "A report about climate change and jobs.",
        )
        evaluation = self.quality.evaluate("site:gov.in climate change -jobs", result)
        self.assertFalse(evaluation["relevant"])
        self.assertEqual(evaluation["excluded_terms"], ("jobs",))

    def test_keeps_field_operator_words_for_query_relevance(self):
        from intelligence.research_intelligence import ResearchQueryIntelligence
        self.assertEqual(
            ResearchQueryIntelligence.normalize_terms('intitle:"climate change"'),
            ("climate", "change"),
        )
