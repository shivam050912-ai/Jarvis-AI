import unittest
from unittest.mock import Mock

from tools.search.duckduckgo import (
    DuckDuckGoLiteConnector,
    _LiteResultParser,
)


HTML = """
<table>
<tr><td>
<a class="result-link"
href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fpython">
Python &amp; Programming</a>
</td></tr>
<tr><td class="result-snippet">
Learn <b>Python</b> programming language.
</td></tr>
<tr><td>
<a class="result-link"
href="//duckduckgo.com/y.js?ad_domain=example.com">
Sponsored result</a>
</td></tr>
<tr><td>
<a class="result-link"
href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fdocs.python.org">
Official Python Docs</a>
</td></tr>
<tr><td class="result-snippet">
Official documentation.
</td></tr>
</table>
"""


class DuckDuckGoTests(unittest.TestCase):
    def make_connector(self, html=HTML, status=200):
        session = Mock()
        response = Mock()
        response.status_code = status
        response.text = html
        session.get.return_value = response
        return DuckDuckGoLiteConnector(session=session), session

    def test_parser_extracts_titles_and_snippets(self):
        parser = _LiteResultParser()
        parser.feed(HTML)
        parser.close()

        self.assertEqual(len(parser.results), 3)
        self.assertIn("Python & Programming", parser.results[0]["title"])
        self.assertIn("Learn", parser.results[0]["snippet"])

    def test_search_extracts_organic_results(self):
        connector, _ = self.make_connector()
        results = connector.search("Python")

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].title, "Python & Programming")
        self.assertEqual(
            results[0].url, "https://example.com/python"
        )
        self.assertIn("Learn Python", results[0].snippet)

    def test_advertisement_is_rejected(self):
        connector, _ = self.make_connector()
        results = connector.search("Python")

        self.assertNotIn(
            "Sponsored result",
            [item.title for item in results]
        )

    def test_direct_external_url_is_allowed(self):
        url = DuckDuckGoLiteConnector._clean_url(
            "https://example.com/page"
        )
        self.assertEqual(url, "https://example.com/page")

    def test_invalid_redirect_is_rejected(self):
        url = DuckDuckGoLiteConnector._clean_url(
            "//duckduckgo.com/l/?rut=tracking"
        )
        self.assertIsNone(url)

    def test_empty_query_rejected(self):
        connector, _ = self.make_connector()
        with self.assertRaises(ValueError):
            connector.search("   ")

    def test_http_error_reported(self):
        connector, _ = self.make_connector(status=403)
        with self.assertRaises(RuntimeError):
            connector.search("Python")

    def test_empty_results_reported(self):
        connector, _ = self.make_connector("<html><body>Blocked</body></html>")
        with self.assertRaises(RuntimeError):
            connector.search("Python")

    def test_timeout_passed_to_request(self):
        connector, session = self.make_connector()
        connector.search("Python")

        self.assertEqual(
            session.get.call_args.kwargs["timeout"], 15
        )


if __name__ == "__main__":
    unittest.main()
