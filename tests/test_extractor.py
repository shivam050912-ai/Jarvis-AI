import unittest
from email.message import Message
from types import SimpleNamespace
from unittest.mock import Mock

from urllib.error import HTTPError

from tools.search.extractor import WebPageExtractor


class ExtractorTests(unittest.TestCase):
    def setUp(self):
        self.transport = Mock()
        self.extractor = WebPageExtractor(
            transport=self.transport
        )
        self.html = b"""<html><head>
        <title>Memory Research</title>
        <meta name="description" content="Research description">
        <link rel="canonical" href="/article">
        <script>hidden script</script>
        <style>hidden style</style>
        </head><body>
        <h1>Human Memory</h1>
        <p>Memory stores information.</p>
        </body></html>"""

    def response(self, status=200, body=None, content_type="text/html; charset=utf-8", location=None):
        headers = Message()
        headers["Content-Type"] = content_type
        if location:
            headers["Location"] = location
        return SimpleNamespace(
            status=status,
            headers=headers,
            body=self.html if body is None else body,
            url="https://example.com/page",
        )

    def test_extracts_page_content(self):
        self.transport.fetch.return_value = self.response()
        result = self.extractor.extract("https://example.com/page")
        self.assertIn("Human Memory", result.text)
        self.assertIn("Memory stores information", result.text)
        self.assertEqual(result.title, "Memory Research")

    def test_extracts_structured_headings_and_paragraphs(self):
        self.transport.fetch.return_value = self.response()
        result = self.extractor.extract("https://example.com/page")
        self.assertEqual(
            [(b.kind, b.text, b.level) for b in result.blocks],
            [
                ("heading", "Human Memory", 1),
                ("paragraph", "Memory stores information.", 0),
            ],
        )

    def test_extracts_list_items(self):
        body = b"<html><body><ul><li>Short term</li><li>Long term</li></ul></body></html>"
        self.transport.fetch.return_value = self.response(body=body)
        result = self.extractor.extract("https://example.com/page")
        self.assertEqual(
            [(b.kind, b.text) for b in result.blocks],
            [("list_item", "Short term"), ("list_item", "Long term")],
        )

    def test_extracts_text_inside_inline_elements(self):
        body = b"<html><body><p>Learn <strong>Python</strong> today.</p></body></html>"
        self.transport.fetch.return_value = self.response(body=body)
        result = self.extractor.extract("https://example.com/page")
        self.assertEqual(result.blocks[0].text, "Learn Python today.")

    def test_preserves_plain_text_with_structured_blocks(self):
        self.transport.fetch.return_value = self.response()
        result = self.extractor.extract("https://example.com/page")
        self.assertIn("Human Memory", result.text)
        self.assertIn("Memory stores information.", result.text)
        self.assertTrue(result.blocks)

    def test_extracts_description(self):
        self.transport.fetch.return_value = self.response()
        result = self.extractor.extract("https://example.com/page")
        self.assertEqual(result.description, "Research description")

    def test_excludes_script_style_and_title_from_body(self):
        self.transport.fetch.return_value = self.response()
        result = self.extractor.extract("https://example.com/page")
        self.assertNotIn("hidden script", result.text)
        self.assertNotIn("hidden style", result.text)
        self.assertNotIn("Memory Research", result.text)

    def test_nested_skipped_elements_do_not_hide_following_content(self):
        body = b"<html><body><script><div>hidden</script><p>Visible text</p></body></html>"
        self.transport.fetch.return_value = self.response(body=body)
        result = self.extractor.extract("https://example.com/page")
        self.assertNotIn("hidden", result.text)
        self.assertIn("Visible text", result.text)

    def test_malformed_nested_skip_recovers_at_outer_close(self):
        body = b"<html><body><script><div>hidden</script><h1>Recovered</h1></body></html>"
        self.transport.fetch.return_value = self.response(body=body)
        result = self.extractor.extract("https://example.com/page")
        self.assertIn("Recovered", result.text)

    def test_head_text_does_not_leak_into_body(self):
        body = b"<html><head><title>Page title</title><div>head noise</div></head><body><p>Body text</p></body></html>"
        self.transport.fetch.return_value = self.response(body=body)
        result = self.extractor.extract("https://example.com/page")
        self.assertEqual(result.title, "Page title")
        self.assertNotIn("head noise", result.text)
        self.assertIn("Body text", result.text)

    def test_resolves_relative_canonical_url(self):
        self.transport.fetch.return_value = self.response()
        result = self.extractor.extract("https://example.com/page")
        self.assertEqual(
            result.canonical_url,
            "https://example.com/article"
        )

    def test_follows_redirect(self):
        self.transport.fetch.side_effect = [
            self.response(status=301, location="/new-page"),
            self.response(),
        ]
        result = self.extractor.extract("https://example.com/page")
        self.assertEqual(self.transport.fetch.call_count, 2)
        self.assertEqual(
            self.transport.fetch.call_args_list[1].args[0],
            "https://example.com/new-page"
        )
        self.assertEqual(result.title, "Memory Research")

    def test_rejects_cross_host_redirect_when_crawler_requests_same_host(self):
        self.transport.fetch.return_value = self.response(
            status=302, location="https://other.example/landing"
        )
        with self.assertRaises(ValueError):
            self.extractor.extract("https://example.com/page", same_host=True)
        self.assertEqual(self.transport.fetch.call_count, 1)

    def test_rejects_redirect_without_location(self):
        self.transport.fetch.return_value = self.response(status=302)
        with self.assertRaises(ValueError):
            self.extractor.extract("https://example.com")

    def test_rejects_too_many_redirects(self):
        self.extractor = WebPageExtractor(
            transport=self.transport,
            max_redirects=1,
        )
        self.transport.fetch.side_effect = [
            self.response(status=302, location="/one"),
            self.response(status=302, location="/two"),
        ]
        with self.assertRaises(ValueError):
            self.extractor.extract("https://example.com")
        self.assertEqual(self.transport.fetch.call_count, 2)

    def test_rejects_non_html_content(self):
        self.transport.fetch.return_value = self.response(
            content_type="application/pdf"
        )
        with self.assertRaises(ValueError):
            self.extractor.extract("https://example.com/file")

    def test_conditional_request_returns_not_modified_metadata(self):
        headers = Message()
        headers["ETag"] = '"v1"'
        headers["Last-Modified"] = "Sun, 14 Dec 2025 10:00:00 GMT"
        self.transport.fetch.return_value = SimpleNamespace(
            status=304, headers=headers, body=b"", url="https://example.com/page"
        )
        result = self.extractor.extract(
            "https://example.com/page",
            conditional_headers={"If-None-Match": '"v1"'},
        )
        self.assertTrue(result.not_modified)
        self.assertEqual(result.etag, '"v1"')
        self.assertTrue(result.fetched_at)
        self.transport.fetch.assert_called_once_with(
            "https://example.com/page", timeout=15,
            max_bytes=2_000_000,
            headers={"If-None-Match": '"v1"'},
        )

    def test_http_error_propagates(self):
        self.transport.fetch.return_value = self.response(status=404)
        with self.assertRaises(HTTPError) as caught:
            self.extractor.extract("https://example.com")
        caught.exception.close()

    def test_respects_max_chars(self):
        self.extractor = WebPageExtractor(
            transport=self.transport,
            max_chars=10,
        )
        self.transport.fetch.return_value = self.response()
        result = self.extractor.extract("https://example.com")
        self.assertLessEqual(len(result.text), 10)

    def test_uses_declared_charset(self):
        body = "<html><body>café</body></html>".encode("latin-1")
        self.transport.fetch.return_value = self.response(
            body=body,
            content_type="text/html; charset=latin-1",
        )
        result = self.extractor.extract("https://example.com")
        self.assertIn("café", result.text)

    def test_passes_limits_to_transport(self):
        self.transport.fetch.return_value = self.response()
        self.extractor.extract("https://example.com")
        self.transport.fetch.assert_called_once_with(
            "https://example.com",
            timeout=15,
            max_bytes=2_000_000,
        )


if __name__ == "__main__":
    unittest.main()
