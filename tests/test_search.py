import unittest

from tools.search import (
    SearchConnector,
    SearchResult,
    SearchManager,
)
from tools.search.quality import SearchQuality


class FakeConnector(SearchConnector):
    def __init__(self, name, results=None, error=None, available=True):
        self.name = name
        self.results = results or []
        self.error = error
        self.available = available

    def is_available(self):
        return self.available

    def search(self, query):
        if self.error:
            raise RuntimeError(self.error)
        return self.results


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.manager = SearchManager()

    def test_register_connector(self):
        self.manager.register(FakeConnector("provider_a"))
        self.assertEqual(len(self.manager.connectors), 1)

    def test_duplicate_connector_rejected(self):
        self.manager.register(FakeConnector("provider_a"))

        with self.assertRaises(ValueError):
            self.manager.register(FakeConnector("provider_a"))

    def test_results_are_standardized(self):
        connector = FakeConnector(
            "provider_a",
            [SearchResult("Python", "https://example.com/python")]
        )
        self.manager.register(connector)

        report = self.manager.search("Python")

        self.assertEqual(len(report.results), 1)
        self.assertEqual(report.results[0].source, "provider_a")

    def test_duplicate_urls_removed(self):
        self.manager.register(FakeConnector(
            "provider_a",
            [SearchResult("Python", "https://example.com/python")]
        ))
        self.manager.register(FakeConnector(
            "provider_b",
            [SearchResult("Python duplicate", "https://example.com/python/")]
        ))

        report = self.manager.search("Python")
        self.assertEqual(len(report.results), 1)

    def test_near_duplicate_syndicated_pages_are_detected_by_content(self):
        quality = SearchQuality(min_score=0)
        first = SearchResult(
            "Climate change report and latest findings",
            "https://publisher-one.example/climate",
            "Climate change affects temperature, rainfall, oceans, ecosystems, "
            "agriculture and public health across many regions.",
        )
        second = SearchResult(
            "Climate change report and latest findings",
            "https://publisher-two.example/copy",
            "Climate change affects temperature, rainfall, oceans, ecosystems, "
            "agriculture and public health across many regions.",
        )
        different = SearchResult(
            "Climate policy analysis",
            "https://publisher-three.example/policy",
            "Policy instruments include emissions pricing, regulation, "
            "infrastructure investment and adaptation funding.",
        )
        self.assertTrue(quality.are_near_duplicates(first, second))
        self.assertFalse(quality.are_near_duplicates(first, different))

    def test_provider_failure_does_not_stop_others(self):
        self.manager.register(FakeConnector(
            "provider_a", error="Network timeout"
        ))
        self.manager.register(FakeConnector(
            "provider_b",
            [SearchResult("Python", "https://example.com/python")]
        ))

        report = self.manager.search("Python")

        self.assertEqual(len(report.results), 1)
        self.assertEqual(len(report.errors), 1)

    def test_unavailable_provider_is_skipped(self):
        self.manager.register(FakeConnector(
            "provider_a", available=False
        ))

        report = self.manager.search("Python")
        self.assertEqual(report.results, [])
        self.assertEqual(report.errors, [])

    def test_empty_query_rejected(self):
        with self.assertRaises(ValueError):
            self.manager.search("   ")

    def test_invalid_result_rejected_by_manager(self):
        self.manager.register(FakeConnector(
            "provider_a", ["not a SearchResult"]
        ))

        report = self.manager.search("Python")
        self.assertEqual(report.results, [])
        self.assertEqual(len(report.errors), 1)


    def test_irrelevant_result_is_rejected(self):
        self.manager.register(FakeConnector(
            "provider_a",
            [SearchResult("Banana recipes", "https://example.com/banana")]
        ))
        report = self.manager.search("Python programming")
        self.assertEqual(report.results, [])
        self.assertEqual(len(report.rejected), 1)
        self.assertEqual(
            report.rejected[0]["reason"],
            "below_relevance_threshold"
        )

    def test_invalid_url_is_rejected(self):
        self.manager.register(FakeConnector(
            "provider_a",
            [SearchResult("Python programming", "javascript:alert(1)")]
        ))
        report = self.manager.search("Python programming")
        self.assertEqual(report.results, [])
        self.assertEqual(report.rejected[0]["reason"], "invalid_url")

    def test_normalized_urls_are_deduplicated(self):
        self.manager.register(FakeConnector(
            "provider_a",
            [SearchResult("Python", "HTTPS://Example.COM:443/python/#intro")]
        ))
        self.manager.register(FakeConnector(
            "provider_b",
            [SearchResult("Python duplicate", "https://example.com/python/")]
        ))
        report = self.manager.search("Python")
        self.assertEqual(len(report.results), 1)



    def test_search_result_rejects_non_string_fields(self):
        from tools.search.base import SearchResult
        with self.assertRaises(ValueError):
            SearchResult(None, "https://example.com")
        with self.assertRaises(TypeError):
            SearchResult("Title", "https://example.com", snippet=None)

    def test_search_quality_rejects_boolean_threshold(self):
        with self.assertRaises(ValueError):
            SearchQuality(min_score=True)

    def test_search_manager_rejects_boolean_worker_count(self):
        with self.assertRaises(ValueError):
            SearchManager(max_workers=True)


    def test_google_is_primary_and_other_providers_are_interleaved(self):
        manager = SearchManager()
        for name in ("google", "bing", "duckduckgo_lite", "wikipedia"):
            manager.register(FakeConnector(name, [
                SearchResult(
                    f"{name} JavaScript programming language {index}",
                    f"https://{name}.example/result/{index}",
                    "JavaScript is a programming language",
                )
                for index in range(1, 5)
            ]))
        report = manager.search("JavaScript programming language")
        providers = [result.source for result in report.results]
        self.assertEqual(providers[:6], [
            "google", "google", "google", "bing", "duckduckgo_lite", "wikipedia"
        ])
        self.assertGreaterEqual(providers.count("google"), 4)


    def test_global_relevance_beats_provider_priority(self):
        manager = SearchManager()
        manager.register(FakeConnector("google", [
            SearchResult(
                "JavaScript programming language overview",
                "https://google.example/weak",
                "A short overview of JavaScript",
            )
        ]))
        manager.register(FakeConnector("bing", [
            SearchResult(
                "JavaScript programming language tutorial and reference",
                "https://bing.example/strong",
                "JavaScript is a programming language with a detailed tutorial and reference",
            )
        ]))
        report = manager.search("JavaScript programming language tutorial")
        self.assertTrue(report.results)
        self.assertEqual(report.results[0].source, "bing")

    def test_provider_priority_rejects_duplicates(self):
        with self.assertRaises(ValueError):
            SearchManager(provider_priority=("google", "google"))

    def test_provider_weights_reject_boolean(self):
        with self.assertRaises(ValueError):
            SearchManager(provider_weights={"google": True})

if __name__ == "__main__":
    unittest.main()
