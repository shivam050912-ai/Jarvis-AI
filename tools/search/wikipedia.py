import re
from html import unescape

import requests

from config.settings import VERSION
from tools.search.base import SearchConnector, SearchResult


class WikipediaConnector(SearchConnector):
    name = "wikipedia"
    API_URL = "https://en.wikipedia.org/w/api.php"

    def __init__(self, timeout=15, max_results=10, session=None):
        if timeout <= 0 or max_results <= 0:
            raise ValueError("Timeout and max_results must be positive")

        self.timeout = timeout
        self.max_results = max_results
        self.session = session or requests.Session()

    def _clean_snippet(self, value):
        value = re.sub(r"<[^>]*>", " ", str(value))
        return " ".join(unescape(value).split())

    def search(self, query):
        if not isinstance(query, str) or not query.strip():
            return []

        response = self.session.get(
            self.API_URL,
            params={
                "action": "query",
                "list": "search",
                "srsearch": query.strip(),
                "format": "json",
                "srlimit": self.max_results,
            },
            headers={"User-Agent": f"JARVIS/{VERSION} research assistant"},
            timeout=self.timeout,
        )
        response.raise_for_status()

        data = response.json()
        items = data.get("query", {}).get("search", [])

        if not isinstance(items, list):
            return []

        results = []
        seen = set()

        for item in items:
            if not isinstance(item, dict):
                continue

            title = str(item.get("title", "")).strip()
            page_id = item.get("pageid")

            if not title or not page_id:
                continue

            url = f"https://en.wikipedia.org/?curid={page_id}"

            if url in seen:
                continue

            seen.add(url)
            results.append(
                SearchResult(
                    title=title,
                    url=url,
                    snippet=self._clean_snippet(item.get("snippet", "")),
                    source=self.name,
                )
            )

            if len(results) >= self.max_results:
                break

        return results
