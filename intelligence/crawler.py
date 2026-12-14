"""Bounded, robots-aware same-site crawler for search-discovered pages.

This is not a whole-web crawler. It expands a search result's local link graph
within strict page/depth/host limits and sends every request through the
validated, DNS-pinned HTTP transport used by the page extractor.
"""
from collections import deque
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

from tools.search.quality import SearchQuality


@dataclass(frozen=True)
class CrawlReport:
    pages: tuple = field(default_factory=tuple)
    errors: tuple = field(default_factory=tuple)
    rejected: tuple = field(default_factory=tuple)


class WebCrawler:
    def __init__(self, extractor, max_pages=3, max_depth=1,
                 max_links_per_page=12, timeout=5, max_bytes=1_000_000,
                 user_agent="JARVIS"):
        for name, value in (("max_pages", max_pages),
                            ("max_links_per_page", max_links_per_page)):
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if not isinstance(max_depth, int) or isinstance(max_depth, bool) or max_depth < 0:
            raise ValueError("max_depth must be a non-negative integer")
        if (not isinstance(timeout, (int, float)) or isinstance(timeout, bool)
                or timeout <= 0):
            raise ValueError("timeout must be a positive number")
        if (not isinstance(max_bytes, int) or isinstance(max_bytes, bool)
                or max_bytes < 1):
            raise ValueError("max_bytes must be a positive integer")
        if not isinstance(user_agent, str) or not user_agent.strip():
            raise ValueError("user_agent must be a non-empty string")
        if not callable(getattr(extractor, "extract", None)):
            raise TypeError("extractor must provide extract(url)")
        if not callable(getattr(getattr(extractor, "transport", None), "fetch", None)):
            raise TypeError("extractor must provide a validated HTTP transport")
        self.extractor = extractor
        self.max_pages = max_pages
        self.max_depth = max_depth
        self.max_links_per_page = max_links_per_page
        self.timeout = float(timeout)
        self.max_bytes = max_bytes
        self.user_agent = user_agent
        self.quality = SearchQuality(min_score=0.0)
        self._robots_cache = {}

    @staticmethod
    def _origin(url):
        parsed = urlsplit(url)
        port = parsed.port
        host = parsed.hostname or ""
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        default = 443 if parsed.scheme.casefold() == "https" else 80
        netloc = host if port in (None, default) else f"{host}:{port}"
        return urlunsplit((parsed.scheme.casefold(), netloc, "", "", ""))

    def _robots_allowed(self, url):
        origin = self._origin(url)
        parser = self._robots_cache.get(origin)
        if parser is None:
            robots_url = origin.rstrip("/") + "/robots.txt"
            parser = RobotFileParser(robots_url)
            try:
                response = self.extractor.transport.fetch(
                    robots_url, timeout=self.timeout, max_bytes=256_000
                )
                if response.status in (404, 410):
                    parser.parse([])
                elif 200 <= response.status < 300:
                    body = response.body.decode("utf-8", errors="replace")
                    parser.parse(body.splitlines())
                else:
                    # Fail closed if the site's crawl policy cannot be read.
                    parser.parse(["User-agent: *", "Disallow: /"])
            except Exception:
                parser.parse(["User-agent: *", "Disallow: /"])
            self._robots_cache[origin] = parser
        return parser.can_fetch(self.user_agent, url)

    def _extract(self, url):
        # WebPageExtractor supports these explicit limits. Do not silently
        # fall back to an unbounded/default fetch if a custom extractor does not.
        return self.extractor.extract(
            url, timeout=self.timeout, max_bytes=self.max_bytes,
            same_host=True,
        )

    def crawl_from_extractions(self, seeds, query, max_pages=None):
        """Breadth-first crawl of relevant links, bounded by host, depth and pages."""
        cap = self.max_pages if max_pages is None else max_pages
        if not isinstance(cap, int) or isinstance(cap, bool) or cap < 1:
            raise ValueError("max_pages must be a positive integer")
        if not isinstance(query, str) or not query.strip():
            raise ValueError("A non-empty query is required for crawling")

        queue = deque()
        seen = set()
        rejected = []
        errors = []
        for seed in seeds:
            seed_url = getattr(seed, "url", "")
            if not self.quality.validate_url(seed_url):
                continue
            seed_host = (urlsplit(seed_url).hostname or "").casefold()
            for link in tuple(getattr(seed, "links", ()) or ())[:self.max_links_per_page]:
                if not self.quality.validate_url(link):
                    rejected.append({"url": str(link), "reason": "invalid_url"})
                    continue
                parsed = urlsplit(link)
                if (parsed.hostname or "").casefold() != seed_host:
                    rejected.append({"url": link, "reason": "cross_host_link"})
                    continue
                normalized = self.quality.normalize_url(link)
                if normalized and normalized not in seen:
                    seen.add(normalized)
                    queue.append((link, seed_host, 1))

        pages = []
        while queue and len(pages) < cap:
            url, root_host, depth = queue.popleft()
            if not self._robots_allowed(url):
                rejected.append({
                    "url": url,
                    "reason": "blocked_by_robots_or_policy_unavailable",
                })
                continue
            try:
                extraction = self._extract(url)
            except Exception as error:
                errors.append({"url": url, "error": str(error)})
                continue

            final_host = (urlsplit(getattr(extraction, "url", url)).hostname or "").casefold()
            if final_host != root_host:
                rejected.append({"url": url, "reason": "redirect_left_seed_host"})
                continue

            quality = self.quality.evaluate_text(
                query, extraction.title, extraction.description,
                extraction.text[:12000], require_body_evidence=True,
            )
            if not quality["relevant"]:
                rejected.append({
                    "url": url, "title": extraction.title,
                    "reason": "crawled_page_not_relevant", "quality": quality,
                })
                continue

            pages.append((extraction, quality))
            if depth >= self.max_depth:
                continue
            child_links = tuple(getattr(extraction, "links", ()) or ())
            for link in child_links[:self.max_links_per_page]:
                if not self.quality.validate_url(link):
                    rejected.append({"url": str(link), "reason": "invalid_url"})
                    continue
                parsed = urlsplit(link)
                if (parsed.hostname or "").casefold() != root_host:
                    rejected.append({"url": link, "reason": "cross_host_link"})
                    continue
                normalized = self.quality.normalize_url(link)
                if normalized and normalized not in seen:
                    seen.add(normalized)
                    queue.append((link, root_host, depth + 1))

        return CrawlReport(tuple(pages), tuple(errors), tuple(rejected))
