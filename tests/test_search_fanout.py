import unittest
from unittest.mock import patch

from tools.search.base import SearchConnector, SearchResult
from tools.search.manager import SearchManager


class FakeConnector(SearchConnector):
    def __init__(self, name, results=None, error=None):
        self.name = name
        self.results = results
        self.error = error
        self.received_query = None

    def search(self, query):
        self.received_query = query
        if self.error:
            raise RuntimeError(self.error)
        return self.results


class SearchFanoutTests(unittest.TestCase):

    def test_all_providers_receive_same_query(self):
        manager = SearchManager()
        providers = [
            FakeConnector("a", []),
            FakeConnector("b", []),
            FakeConnector("c", []),
        ]
        for provider in providers:
            manager.register(provider)

        manager.search("Python programming")

        self.assertTrue(all(
            p.received_query == "Python programming"
            for p in providers
        ))

    def test_results_are_ranked_by_relevance(self):
        manager = SearchManager()
        manager.register(FakeConnector("a", [
            SearchResult(
                "Python",
                "https://example.com/weak",
                "A programming language"
            ),
            SearchResult(
                "Python programming language",
                "https://example.com/strong",
                "Python programming language tutorial"
            ),
        ]))

        report = manager.search("Python programming language")

        self.assertEqual(len(report.results), 1)
        self.assertEqual(
            report.results[0].url,
            "https://example.com/strong"
        )
        self.assertTrue(any(
            item["title"] == "Python" for item in report.rejected
        ))

    def test_duplicate_keeps_stronger_result(self):
        manager = SearchManager()
        manager.register(FakeConnector("a", [
            SearchResult("Python", "https://example.com/page")
        ]))
        manager.register(FakeConnector("b", [
            SearchResult(
                "Python programming language",
                "https://example.com/page/",
                "Python programming language tutorial"
            )
        ]))

        report = manager.search("Python programming language")

        self.assertEqual(len(report.results), 1)
        self.assertEqual(report.results[0].source, "b")

    def test_bad_result_does_not_discard_valid_results(self):
        manager = SearchManager()
        manager.register(FakeConnector("a", [
            "invalid result",
            SearchResult(
                "Python programming",
                "https://example.com/python"
            ),
        ]))

        report = manager.search("Python programming")

        self.assertEqual(len(report.results), 1)
        self.assertEqual(len(report.errors), 1)

    def test_provider_failure_does_not_stop_fanout(self):
        manager = SearchManager()
        manager.register(FakeConnector("a", error="timeout"))
        manager.register(FakeConnector("b", [
            SearchResult(
                "Python programming",
                "https://example.com/python"
            )
        ]))

        report = manager.search("Python programming")

        self.assertEqual(len(report.results), 1)
        self.assertEqual(len(report.errors), 1)

    def test_empty_provider_list(self):
        self.assertEqual(SearchManager().search("Python").results, [])

    def test_invalid_worker_count(self):
        with self.assertRaises(ValueError):
            SearchManager(max_workers=0)

    def test_query_is_trimmed(self):
        manager = SearchManager()
        provider = FakeConnector("a", [])
        manager.register(provider)

        manager.search("  Python  ")

        self.assertEqual(provider.received_query, "Python")


if __name__ == "__main__":
    unittest.main()
