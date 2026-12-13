import base64
import unittest
from unittest.mock import Mock
from urllib.parse import urlencode

from tools.search.bing import BingConnector, _BingResultParser


def bing_redirect(url):
    encoded = base64.urlsafe_b64encode(
        url.encode()
    ).decode().rstrip("=")

    return "https://www.bing.com/ck/a?" + urlencode({
        "u": "a1" + encoded
    })


HTML = """
<ol>
<li class="b_algo">
<h2><a href="https://www.bing.com/ck/a?u=a1">
Python <strong>Official</strong> Docs</a></h2>
<div class="b_caption">
<p>Official Python documentation.</p>
</div>
</li>
<li class="b_algo">
<h2><a href="REDIRECT">
Python Tutorial</a></h2>
<div class="b_caption">
<p>Learn Python programming.</p>
</div>
</li>
</ol>
"""


class BingTests(unittest.TestCase):
    def make_connector(self, content=HTML, status=200):
        session = Mock()
        response = Mock()
        response.status_code = status
        response.text = content
        session.get.return_value = response
        return BingConnector(session=session), session

    def test_parser_extracts_results(self):
        parser = _BingResultParser()
        parser.feed(HTML)
        parser.close()

        self.assertEqual(len(parser.results), 2)
        self.assertIn("Python Official", parser.results[0]["title"])
        self.assertIn(
            "Official Python",
            parser.results[0]["snippet"]
        )

    def test_decodes_bing_redirect(self):
        url = bing_redirect("https://www.python.org/")
        self.assertEqual(
            BingConnector._clean_url(url),
            "https://www.python.org/"
        )

    def test_direct_external_url_allowed(self):
        self.assertEqual(
            BingConnector._clean_url("https://example.com/page"),
            "https://example.com/page"
        )

    def test_bing_internal_url_rejected(self):
        self.assertIsNone(
            BingConnector._clean_url(
                "https://www.bing.com/search?q=test"
            )
        )

    def test_invalid_redirect_rejected(self):
        self.assertIsNone(
            BingConnector._clean_url(
                "https://www.bing.com/ck/a?u=invalid"
            )
        )

    def test_unsafe_scheme_rejected(self):
        self.assertIsNone(
            BingConnector._clean_url("javascript:alert(1)")
        )

    def test_search_extracts_organic_results(self):
        target = bing_redirect("https://www.python.org/")
        content = HTML.replace(
            "https://www.bing.com/ck/a?u=a1", target
        ).replace("REDIRECT", "https://example.com/tutorial")

        connector, _ = self.make_connector(content)
        results = connector.search("Python")

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].title, "Python Official Docs")
        self.assertEqual(results[0].url, "https://www.python.org/")
        self.assertEqual(results[0].source, "bing")
        self.assertIn("Official Python", results[0].snippet)

    def test_duplicate_urls_removed(self):
        content = """
        <li class="b_algo">
        <h2><a href="https://example.com/">First</a></h2>
        </li>
        <li class="b_algo">
        <h2><a href="https://example.com/">Second</a></h2>
        </li>
        """
        connector, _ = self.make_connector(content)
        self.assertEqual(len(connector.search("test")), 1)

    def test_empty_query_rejected(self):
        connector, _ = self.make_connector()
        with self.assertRaises(ValueError):
            connector.search("  ")

    def test_http_error_reported(self):
        connector, _ = self.make_connector(status=403)
        with self.assertRaises(RuntimeError):
            connector.search("Python")

    def test_empty_results_reported(self):
        connector, _ = self.make_connector("<html>Blocked</html>")
        with self.assertRaises(RuntimeError):
            connector.search("Python")

    def test_timeout_passed(self):
        content = HTML.replace(
            "https://www.bing.com/ck/a?u=a1",
            "https://example.com/"
        ).replace("REDIRECT", "https://example.org/")
        connector, session = self.make_connector(content)
        connector.search("Python")
        self.assertEqual(
            session.get.call_args.kwargs["timeout"], 15
        )


if __name__ == "__main__":
    unittest.main()
