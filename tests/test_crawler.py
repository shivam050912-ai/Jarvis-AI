import unittest
from email.message import Message
from types import SimpleNamespace

from intelligence.crawler import WebCrawler
from tools.search.extractor import WebPageExtractor


class FakeTransport:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def fetch(self, url, timeout=15, max_bytes=2_000_000):
        self.calls.append(url)
        response = self.routes.get(url)
        if response is None:
            return SimpleNamespace(status=404, headers=Message(), body=b"", url=url)
        return response


def response(url, body=b"", status=200, headers=None):
    message = Message()
    message["Content-Type"] = "text/html; charset=utf-8"
    if headers:
        for key, value in headers.items():
            message[key] = value
    return SimpleNamespace(status=status, headers=message, body=body, url=url)


class WebCrawlerTests(unittest.TestCase):
    def test_crawls_relevant_same_host_pages_breadth_first(self):
        root = "https://example.com"
        pages = {
            root + "/robots.txt": response(root + "/robots.txt", status=404),
            root + "/a": response(root + "/a", b"""<html><head><title>Photosynthesis overview</title></head><body>
                <h1>Photosynthesis</h1><p>Photosynthesis converts light energy into chemical energy.</p>
                <a href='/b'>Next page</a><a href='https://outside.invalid/c'>External</a>
            </body></html>"""),
            root + "/b": response(root + "/b", b"""<html><head><title>Photosynthesis details</title></head><body>
                <h1>Photosynthesis</h1><p>Photosynthesis uses water and carbon dioxide to make sugars.</p>
            </body></html>"""),
        }
        transport = FakeTransport(pages)
        extractor = WebPageExtractor(transport=transport)
        crawler = WebCrawler(extractor, max_pages=2, max_depth=2)
        seed = SimpleNamespace(url=root + "/seed", links=(
            root + "/a", "https://outside.invalid/c",
        ))

        report = crawler.crawl_from_extractions((seed,), "photosynthesis")

        self.assertEqual(len(report.pages), 2)
        self.assertIn(root + "/a", [item[0].url for item in report.pages])
        self.assertIn(root + "/b", [item[0].url for item in report.pages])
        self.assertTrue(any(item["reason"] == "cross_host_link" for item in report.rejected))

    def test_robots_disallow_blocks_page_fetch(self):
        root = "https://example.com"
        robots = response(
            root + "/robots.txt",
            b"User-agent: *\nDisallow: /blocked\n",
            status=200,
            headers={"Content-Type": "text/plain"},
        )
        transport = FakeTransport({root + "/robots.txt": robots})
        crawler = WebCrawler(WebPageExtractor(transport=transport))
        seed = SimpleNamespace(url=root + "/seed", links=(root + "/blocked",))

        report = crawler.crawl_from_extractions((seed,), "photosynthesis")

        self.assertEqual(report.pages, ())
        self.assertTrue(any("robots" in item["reason"] for item in report.rejected))
        self.assertEqual(transport.calls, [root + "/robots.txt"])

    def test_page_and_depth_limits_are_validated(self):
        crawler = WebCrawler(WebPageExtractor(transport=FakeTransport({})))
        for value in (0, -1, True, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    WebCrawler(crawler.extractor, max_pages=value)
        with self.assertRaises(ValueError):
            WebCrawler(crawler.extractor, max_depth=-1)


if __name__ == "__main__":
    unittest.main()
