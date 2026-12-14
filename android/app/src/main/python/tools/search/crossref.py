"""Crossref scholarly-metadata search connector."""
import requests
import threading
import time

from config.settings import VERSION, DEFAULT_KNOWLEDGE_DB_PATH
from memory.crossref_cache import store_crossref_records
from tools.search.base import SearchConnector, SearchResult


class CrossrefConnector(SearchConnector):
    name = "crossref"
    API_URL = "https://api.crossref.org/works"

    def __init__(self, timeout=10, max_results=5, session=None, cache_path=None):
        if timeout <= 0 or max_results <= 0:
            raise ValueError("Timeout and max_results must be positive")
        self.timeout = timeout
        self.max_results = min(int(max_results), 20)
        self.session = session or requests.Session()
        self.cache_path = cache_path or DEFAULT_KNOWLEDGE_DB_PATH
        self._request_lock = threading.Lock()
        self._last_request_at = 0.0

    def search(self, query):
        if not isinstance(query, str) or not query.strip():
            return []
        with self._request_lock:
            # Crossref's public query pool is intentionally used politely at
            # no more than one request per second, even during query fan-out.
            wait = 1.0 - (time.monotonic() - self._last_request_at)
            if wait > 0:
                time.sleep(wait)
            response = self.session.get(
                self.API_URL,
                params={
                    "query.bibliographic": query.strip(),
                    "rows": self.max_results,
                    "select": "DOI,title,author,published,published-online,published-print,created,container-title,publisher,type,URL,indexed",
                },
                headers={"User-Agent": f"JARVIS/{VERSION} personal research assistant"},
                timeout=self.timeout,
            )
            self._last_request_at = time.monotonic()
        response.raise_for_status()
        data = response.json()
        items = data.get("message", {}).get("items", []) if isinstance(data, dict) else []
        if not isinstance(items, list):
            raise RuntimeError("Crossref returned a malformed works response")

        results = []
        valid_items = []
        for item in items:
            if not isinstance(item, dict):
                continue
            titles = item.get("title") or []
            title = str(titles[0]).strip() if titles else ""
            doi = str(item.get("DOI", "")).strip()
            if not title or not doi:
                continue
            authors = []
            for author in item.get("author") or []:
                if isinstance(author, dict):
                    name = " ".join(str(author.get(k, "")).strip() for k in ("given", "family")).strip()
                    if name:
                        authors.append(name)
            containers = item.get("container-title") or []
            journal = str(containers[0]).strip() if containers else ""
            year = ""
            for date_key in ("published", "published-online", "published-print", "created"):
                date = item.get(date_key)
                parts = date.get("date-parts") if isinstance(date, dict) else None
                if parts and isinstance(parts[0], list) and parts[0]:
                    year = str(parts[0][0])
                    break
            details = []
            if authors:
                details.append("Authors: " + ", ".join(authors[:6]))
            if journal:
                details.append("Journal: " + journal)
            if year:
                details.append("Year: " + year)
            if item.get("publisher"):
                details.append("Publisher: " + str(item["publisher"]))
            details.append("DOI: " + doi)
            # Abstracts are intentionally not requested or cached because
            # Crossref records may contain publisher/author-copyrighted text.
            snippet = ". ".join(details)
            results.append(SearchResult(
                title=title,
                url=f"https://doi.org/{doi}",
                snippet=snippet,
                source=self.name,
                source_type="scholarly_metadata",
                source_signals=("doi", "bibliographic_metadata"),
                metadata_completeness=0.85 if authors and year else 0.65,
            ))
            valid_items.append(item)

        if valid_items:
            store_crossref_records(valid_items, db_path=self.cache_path)
        return results
