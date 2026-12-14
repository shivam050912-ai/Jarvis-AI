import unittest

from tools.search.google import GoogleConnector, _GoogleResultParser


class FakeResponse:
    def __init__(self, text, status_code=200, url="https://www.google.com/search?q=test"):
        self.text = text
        self.status_code = status_code
        self.url = url


class FakeSession:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error:
            raise self.error
        return self.response


class GoogleConnectorTests(unittest.TestCase):
    HTML = '''
    <html><body>
      <div class="MjjYud"><div class="g">
        <div class="yuRUbf"><a href="https://example.com/photosynthesis">
          <h3>Photosynthesis - Example</h3>
        </a></div>
        <div class="VwiC3b">Plants use sunlight to make food.</div>
      </div></div>
    </body></html>
    '''

    def test_parser_extracts_organic_result(self):
        parser = _GoogleResultParser()
        parser.feed(self.HTML)
        parser.close()
        self.assertEqual(len(parser.results), 1)
        self.assertEqual(parser.results[0]["title"], "Photosynthesis - Example")
        self.assertEqual(parser.results[0]["url"], "https://example.com/photosynthesis")
        self.assertIn("sunlight", parser.results[0]["snippet"])

    def test_search_returns_standard_search_result(self):
        session = FakeSession(FakeResponse(self.HTML))
        connector = GoogleConnector(session=session)
        result = connector.search("photosynthesis")[0]
        self.assertEqual(result.source, "google")
        self.assertEqual(result.title, "Photosynthesis - Example")
        self.assertIn("example.com", result.url)
        self.assertEqual(session.calls[0][1]["params"]["gl"], "in")

    def test_google_redirect_is_unwrapped(self):
        url = "https://www.google.com/url?q=https%3A%2F%2Fexample.com%2Fpage"
        self.assertEqual(GoogleConnector._clean_url(url), "https://example.com/page")

    def test_google_internal_and_non_http_links_are_rejected(self):
        self.assertIsNone(GoogleConnector._clean_url("https://www.google.com/search?q=x"))
        self.assertIsNone(GoogleConnector._clean_url("https://www.google.co.in/search?q=x"))
        self.assertIsNone(GoogleConnector._clean_url("javascript:alert(1)"))

    def test_google_co_in_redirect_is_unwrapped(self):
        url = "https://www.google.co.in/url?q=https%3A%2F%2Fexample.com%2Fpage"
        self.assertEqual(GoogleConnector._clean_url(url), "https://example.com/page")

    def test_block_page_fails_closed(self):
        session = FakeSession(FakeResponse("Our systems have detected unusual traffic."))
        connector = GoogleConnector(session=session)
        with self.assertRaisesRegex(RuntimeError, "blocked"):
            connector.search("photosynthesis")

    def test_unparseable_page_does_not_become_a_fake_result(self):
        session = FakeSession(FakeResponse("<html><body>consent page</body></html>"))
        connector = GoogleConnector(session=session)
        with self.assertRaisesRegex(RuntimeError, "no parseable organic results"):
            connector.search("photosynthesis")

    def test_non_200_response_is_reported(self):
        connector = GoogleConnector(session=FakeSession(FakeResponse("", 503)))
        with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
            connector.search("photosynthesis")

    def test_empty_query_is_rejected(self):
        with self.assertRaises(ValueError):
            GoogleConnector(session=FakeSession()).search("  ")


if __name__ == "__main__":
    unittest.main()
