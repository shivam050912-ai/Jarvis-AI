import base64
import re
from html.parser import HTMLParser
from urllib.parse import urlparse, parse_qs
import html
import requests

from tools.search.base import SearchConnector, SearchResult


class _BingResultParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self.current = None
        self.in_title = False
        self.in_snippet = False

    def _finish(self):
        if self.current:
            self.results.append(self.current)
            self.current = None
        self.in_title = False
        self.in_snippet = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()

        if tag == "li" and "b_algo" in classes:
            self._finish()
            self.current = {
                "title": "",
                "url": "",
                "snippet": ""
            }

        elif self.current and tag == "h2":
            self.in_title = True

        elif self.current and tag == "a" and self.in_title:
            self.current["url"] = attrs.get("href", "")

        elif self.current and tag == "div" and "b_caption" in classes:
            self.in_snippet = True

    def handle_data(self, data):
        if not self.current:
            return

        if self.in_title:
            self.current["title"] += data
        elif self.in_snippet:
            self.current["snippet"] += data

    def handle_endtag(self, tag):
        if tag == "h2":
            self.in_title = False
        elif tag == "div" and self.in_snippet:
            self.in_snippet = False
        elif tag == "li" and self.current:
            self._finish()

    def close(self):
        super().close()
        self._finish()


class BingConnector(SearchConnector):
    name = "bing"

    def __init__(self, timeout=15, max_results=10, session=None):
        self.timeout = timeout
        self.max_results = max_results
        self.session = session or requests.Session()

    def search(self, query):
        query = query.strip()

        if not query:
            raise ValueError("Search query cannot be empty")

        response = self.session.get(
            "https://www.bing.com/search",
            params={"q": query},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=self.timeout
        )

        if response.status_code != 200:
            raise RuntimeError(
                f"Bing returned HTTP {response.status_code}"
            )

        parser = _BingResultParser()
        parser.feed(response.text)
        parser.close()

        results = []
        seen = set()

        for item in parser.results:
            title = " ".join(item["title"].split())
            raw_url = html.unescape(item["url"].strip())
            snippet = " ".join(item["snippet"].split())

            if not title or not raw_url:
                continue

            url = self._clean_url(raw_url)

            if not url or url in seen:
                continue

            seen.add(url)

            results.append(SearchResult(
                title=title,
                url=url,
                snippet=snippet,
                source=self.name
            ))

            if len(results) >= self.max_results:
                break

        if not results:
            raise RuntimeError(
                "No valid organic results found; "
                "Bing response may be blocked or unsupported"
            )

        return results

    @staticmethod
    def _clean_url(raw_url):
        try:
            parsed = urlparse(raw_url)

            if parsed.hostname and parsed.hostname.lower() == "www.bing.com":
                if parsed.path != "/ck/a":
                    return None

                encoded = parse_qs(parsed.query).get("u", [""])[0]

                if not encoded.startswith("a1"):
                    return None

                data = encoded[2:]
                data += "=" * (-len(data) % 4)

                raw_url = base64.urlsafe_b64decode(
                    data
                ).decode("utf-8")

            parsed = urlparse(raw_url)

            if parsed.scheme not in ("http", "https"):
                return None

            if not parsed.hostname or parsed.username or parsed.password:
                return None

            host = parsed.hostname.lower()

            if host == "bing.com" or host.endswith(".bing.com"):
                return None

            return raw_url

        except (ValueError, UnicodeDecodeError):
            return None
