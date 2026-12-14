"""Best-effort, no-key Google organic-result connector.

Google's HTML is not a stable public API. The connector fails closed when it
receives a consent/CAPTCHA/block page or cannot parse organic results, allowing
other providers to continue without treating page chrome as search results.
"""
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlparse
import html
import re

import requests

from tools.search.base import SearchConnector, SearchResult


class _GoogleResultParser(HTMLParser):
    _RESULT_CLASSES = {"MjjYud", "g", "tF2Cxc"}
    _SNIPPET_CLASSES = {"VwiC3b", "yXK7lf", "aCOpRe"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.results = []
        self.current = None
        self._stack = []
        self._result_depth = None
        self._title_depth = None
        self._snippet_depth = None
        self._anchor_depth = None
        self._anchor_href = ""

    def _finish(self):
        if self.current:
            title = " ".join(self.current["title"].split())
            snippet = " ".join(self.current["snippet"].split())
            url = self.current["url"].strip()
            if title and url:
                self.results.append({"title": title, "url": url, "snippet": snippet})
        self.current = None
        self._result_depth = None
        self._title_depth = None
        self._snippet_depth = None
        self._anchor_depth = None
        self._anchor_href = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        depth = len(self._stack) + 1

        if tag == "div" and self.current is None and classes.intersection(self._RESULT_CLASSES):
            self.current = {"title": "", "url": "", "snippet": ""}
            self._result_depth = depth
        elif self.current is not None:
            if tag == "a" and self._anchor_depth is None:
                self._anchor_depth = depth
                self._anchor_href = html.unescape(attrs.get("href", "").strip())
            if tag == "h3":
                self._title_depth = depth
                if not self.current["url"] and self._anchor_href:
                    self.current["url"] = self._anchor_href
            if tag in {"div", "span"} and classes.intersection(self._SNIPPET_CLASSES):
                self._snippet_depth = depth

        self._stack.append((tag, classes))

    def handle_data(self, data):
        if self.current is None:
            return
        depth = len(self._stack)
        if self._title_depth is not None and depth >= self._title_depth:
            self.current["title"] += data
        if self._snippet_depth is not None and depth >= self._snippet_depth:
            self.current["snippet"] += data

    def handle_endtag(self, tag):
        if not self._stack:
            return
        depth = len(self._stack)

        if tag == "h3" and self._title_depth == depth:
            self._title_depth = None
        if tag == "a" and self._anchor_depth == depth:
            self._anchor_depth = None
            self._anchor_href = ""
        if tag in {"div", "span"} and self._snippet_depth == depth:
            self._snippet_depth = None
        if tag == "div" and self._result_depth == depth:
            self._finish()

        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                del self._stack[index:]
                break

    def close(self):
        super().close()
        self._finish()


class GoogleConnector(SearchConnector):
    name = "google"
    SEARCH_URL = "https://www.google.com/search"
    _BLOCK_MARKERS = (
        "our systems have detected unusual traffic",
        "not a robot",
        "captcha",
        "before you continue to google",
    )

    def __init__(self, timeout=8, max_results=5, session=None, country="in", language="en"):
        if timeout <= 0 or max_results <= 0:
            raise ValueError("Timeout and max_results must be positive")
        self.timeout = timeout
        self.max_results = max_results
        self.country = country
        self.language = language
        self.session = session or requests.Session()

    @staticmethod
    def _clean_url(raw_url):
        try:
            raw_url = html.unescape(str(raw_url).strip())
            parsed = urlparse(raw_url)
            host = (parsed.hostname or "").lower()

            if host in {
                "google.com", "www.google.com", "google.co.in", "www.google.co.in",
            }:
                if parsed.path != "/url":
                    return None
                params = parse_qs(parsed.query)
                raw_url = (params.get("q") or params.get("url") or [""])[0]
                parsed = urlparse(raw_url)
                host = (parsed.hostname or "").lower()

            if parsed.scheme not in {"http", "https"} or not host:
                return None
            if parsed.username or parsed.password:
                return None
            if host in {"google.com", "google.co.in"} or host.endswith(".google.com") or host.endswith(".google.co.in"):
                return None
            if host in {"webcache.googleusercontent.com", "policies.google.com"}:
                return None
            return raw_url
        except (TypeError, ValueError):
            return None

    def search(self, query):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Search query cannot be empty")

        response = self.session.get(
            self.SEARCH_URL,
            params={"q": query.strip(), "num": self.max_results, "hl": self.language, "gl": self.country},
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=self.timeout,
        )
        if response.status_code != 200:
            raise RuntimeError(f"Google returned HTTP {response.status_code}")

        page = response.text or ""
        page_lower = page.casefold()
        final_host = (urlparse(getattr(response, "url", self.SEARCH_URL)).hostname or "").lower()
        if final_host.endswith("google.com") and "consent" in final_host:
            raise RuntimeError("Google returned a consent page")
        if any(marker in page_lower for marker in self._BLOCK_MARKERS):
            raise RuntimeError("Google search is temporarily blocked or requires verification")

        parser = _GoogleResultParser()
        parser.feed(page)
        parser.close()

        results = []
        seen = set()
        for item in parser.results:
            url = self._clean_url(item["url"])
            title = " ".join(item["title"].split())
            snippet = re.sub(r"\s+", " ", item["snippet"]).strip()
            if not url or not title:
                continue
            key = url.split("#", 1)[0].rstrip("/").casefold()
            if key in seen:
                continue
            seen.add(key)
            results.append(SearchResult(title, url, snippet, self.name))
            if len(results) >= self.max_results:
                break

        if not results:
            raise RuntimeError(
                "Google returned no parseable organic results; the page format "
                "may have changed or access may be restricted"
            )
        return results
