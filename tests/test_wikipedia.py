import unittest
from unittest.mock import Mock

import requests

from tools.search.wikipedia import WikipediaConnector


class WikipediaTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock()
        self.response = Mock()
        self.session.get.return_value = self.response
        self.response.json.return_value = {
            "query": {
                "search": [
                    {
                        "title": "Human memory",
                        "pageid": 123,
                        "snippet": "Human <span>memory</span> research"
                    },
                    {
                        "title": "Explicit memory",
                        "pageid": 456,
                        "snippet": "A type of long-term memory"
                    }
                ]
            }
        }
        self.connector = WikipediaConnector(session=self.session)

    def test_returns_search_results(self):
        results = self.connector.search("human memory")
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].title, "Human memory")
        self.assertEqual(results[0].source, "wikipedia")

    def test_builds_article_url(self):
        result = self.connector.search("memory")[0]
        self.assertEqual(
            result.url,
            "https://en.wikipedia.org/?curid=123"
        )

    def test_cleans_html_snippets(self):
        result = self.connector.search("memory")[0]
        self.assertEqual(result.snippet, "Human memory research")

    def test_sends_api_parameters(self):
        self.connector.search("human memory")
        kwargs = self.session.get.call_args.kwargs
        self.assertEqual(kwargs["params"]["srsearch"], "human memory")
        self.assertEqual(kwargs["params"]["format"], "json")
        self.assertEqual(kwargs["timeout"], 15)

    def test_empty_query_returns_empty_list(self):
        self.assertEqual(self.connector.search("  "), [])
        self.session.get.assert_not_called()

    def test_empty_results(self):
        self.response.json.return_value = {"query": {"search": []}}
        self.assertEqual(self.connector.search("unknown"), [])

    def test_skips_invalid_items(self):
        self.response.json.return_value = {
            "query": {
                "search": [
                    {"title": "", "pageid": 1},
                    {"title": "Missing ID"},
                    {"title": "Valid", "pageid": 9}
                ]
            }
        }
        results = self.connector.search("test")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].title, "Valid")

    def test_http_error_propagates(self):
        self.response.raise_for_status.side_effect = (
            requests.HTTPError("HTTP error")
        )
        with self.assertRaises(requests.HTTPError):
            self.connector.search("test")

    def test_timeout_propagates(self):
        self.session.get.side_effect = requests.Timeout("timeout")
        with self.assertRaises(requests.Timeout):
            self.connector.search("test")

    def test_respects_result_limit(self):
        self.connector = WikipediaConnector(
            max_results=1,
            session=self.session
        )
        results = self.connector.search("memory")
        self.assertEqual(len(results), 1)

    def test_duplicate_urls_are_removed(self):
        self.response.json.return_value = {
            "query": {
                "search": [
                    {"title": "First", "pageid": 10},
                    {"title": "Duplicate", "pageid": 10}
                ]
            }
        }
        results = self.connector.search("test")
        self.assertEqual(len(results), 1)

    def test_invalid_limits_are_rejected(self):
        with self.assertRaises(ValueError):
            WikipediaConnector(max_results=0)


if __name__ == "__main__":
    unittest.main()
