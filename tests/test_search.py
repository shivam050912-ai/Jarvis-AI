import unittest

from tools.search import (
    SearchConnector,
    SearchResult,
    SearchManager,
)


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



if __name__ == "__main__":
    unittest.main()
