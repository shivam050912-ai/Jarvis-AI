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
