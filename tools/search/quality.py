from urllib.parse import urlsplit, urlunsplit

from memory.text import tokenize


class SearchQuality:
    def __init__(self, min_score=0.20):
        if not 0 <= min_score <= 1:
            raise ValueError("min_score must be between 0 and 1")
        self.min_score = min_score

    def validate_url(self, url):
        if not isinstance(url, str) or not url.strip():
            return False

        try:
            parsed = urlsplit(url.strip())
            hostname = parsed.hostname
            port = parsed.port
            return (
                parsed.scheme.lower() in {"http", "https"}
                and bool(hostname)
                and parsed.username is None
                and parsed.password is None
                and (port is None or 1 <= port <= 65535)
            )
        except ValueError:
            return False

    def normalize_url(self, url):
        if not self.validate_url(url):
            return None

        parsed = urlsplit(url.strip())
        scheme = parsed.scheme.lower()
        host = parsed.hostname.lower()

        if ":" in host and not host.startswith("["):
            host = f"[{host}]"

        port = parsed.port
        if port and not (
            (scheme == "http" and port == 80)
            or (scheme == "https" and port == 443)
        ):
            host = f"{host}:{port}"

        path = parsed.path.rstrip("/") or "/"

        return urlunsplit((
            scheme,
            host,
            path,
            parsed.query,
            ""
        ))

    def score(self, query, text):
        query_words = tokenize(query)
        text_words = tokenize(text)

        if not query_words or not text_words:
            return 0.0

        overlap = len(query_words & text_words)
        precision = overlap / len(text_words)
        recall = overlap / len(query_words)

        if precision + recall == 0:
            return 0.0

        return 2 * precision * recall / (precision + recall)

    def evaluate(self, query, result):
        valid_url = self.validate_url(result.url)

        title_score = self.score(query, result.title)
        snippet_score = self.score(query, result.snippet)

        relevance = (
            title_score * 0.70
            + snippet_score * 0.30
        )

        return {
            "valid_url": valid_url,
            "normalized_url": (
                self.normalize_url(result.url)
                if valid_url else None
            ),
            "title_score": title_score,
            "snippet_score": snippet_score,
            "relevance": relevance,
            "relevant": (
                valid_url and relevance >= self.min_score
            ),
        }
