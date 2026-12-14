from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, parse_qs
import requests

from tools.search.base import SearchConnector, SearchResult


class _LiteResultParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self.current = None
        self.in_anchor = False
        self.in_snippet = False

    def _finish(self):
        if self.current:
            self.results.append(self.current)
            self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()

        if tag == "a" and "result-link" in classes:
            self._finish()
            self.current = {
                "title": "",
                "url": attrs.get("href", ""),
                "snippet": ""
            }
            self.in_anchor = True

        elif tag == "td" and "result-snippet" in classes:
            self.in_snippet = True

    def handle_data(self, data):
        if self.current:
            if self.in_anchor:
                self.current["title"] += data
            elif self.in_snippet:
                self.current["snippet"] += data

    def handle_endtag(self, tag):
        if tag == "a" and self.in_anchor:
            self.in_anchor = False
        elif tag == "td" and self.in_snippet:
            self.in_snippet = False

    def close(self):
        super().close()
        self._finish()


class DuckDuckGoLiteConnector(SearchConnector):
    name = "duckduckgo_lite"

    def __init__(self, timeout=15, max_results=10, session=None):
        self.timeout = timeout
        self.max_results = max_results
        self.session = session or requests.Session()

    def search(self, query):
        query = query.strip()
        if not query:
            raise ValueError("Search query cannot be empty")

        response = self.session.get(
            "https://lite.duckduckgo.com/lite/",
            params={"q": query},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=self.timeout
        )

        if response.status_code != 200:
            raise RuntimeError(
                f"DuckDuckGo returned HTTP {response.status_code}"
            )

        parser = _LiteResultParser()
        parser.feed(response.text)
        parser.close()

        results = []
        seen = set()

        for item in parser.results:
            title = " ".join(item["title"].split())
            raw_url = item["url"].strip()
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
                "No valid organic results found; response may be blocked "
                "or contain an unsupported page format"
            )

        return results

    @staticmethod
    def _clean_url(raw_url):
        url = urljoin("https://duckduckgo.com/", raw_url)
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https"):
            return None

        host = (parsed.hostname or "").lower()

        if host == "duckduckgo.com" or host.endswith(".duckduckgo.com"):
            params = parse_qs(parsed.query)

            if parsed.path == "/l/":
                destinations = params.get("uddg", [])
                if not destinations:
                    return None
                url = destinations[0]
                parsed = urlparse(url)
            else:
                return None

        if parsed.scheme not in ("http", "https"):
            return None

        if not parsed.hostname:
            return None

        if parsed.username or parsed.password:
            return None

        return url
