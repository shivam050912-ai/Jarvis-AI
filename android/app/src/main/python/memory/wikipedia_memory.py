"""Fast, read-only retrieval from the existing Simple English Wikipedia FTS5 DB."""
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3
import os
import threading

from intelligence.answer_modes import build_extractive_answer
from intelligence.research_intelligence import ResearchQueryIntelligence
from config.settings import DEFAULT_KNOWLEDGE_DB_PATH

DEFAULT_WIKIPEDIA_DB = DEFAULT_KNOWLEDGE_DB_PATH
LEGACY_WIKIPEDIA_DB = Path.home() / "SEIA" / "database" / "seia.db"
_STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been",
    "being", "what", "who", "where", "when", "why", "how", "do",
    "does", "did", "can", "could", "would", "should", "of", "to",
    "in", "on", "at", "by", "for", "from", "and", "or", "about",
    "tell", "me", "explain", "define",
}


@dataclass(frozen=True)
class WikipediaArticle:
    title: str
    body: str
    score: float
    source: str = "wikipedia"


class WikipediaMemory:
    def __init__(self, db_path=None, max_results=5, cache_size=128):
        self.fallback_db_paths = ()
        if db_path is not None:
            self.db_path = Path(db_path).expanduser()
        elif os.environ.get("JARVIS_DISABLE_WIKIPEDIA") == "1":
            self.db_path = None
        else:
            configured = (
                os.environ.get("JARVIS_KNOWLEDGE_DB_PATH")
                or os.environ.get("JARVIS_WIKIPEDIA_DB_PATH")
            )
            if configured:
                self.db_path = Path(configured).expanduser()
            else:
                self.db_path = DEFAULT_WIKIPEDIA_DB
                if LEGACY_WIKIPEDIA_DB != self.db_path:
                    self.fallback_db_paths = (LEGACY_WIKIPEDIA_DB,)
        if not isinstance(max_results, int) or isinstance(max_results, bool) or max_results < 1:
            raise ValueError("max_results must be a positive integer")
        if not isinstance(cache_size, int) or isinstance(cache_size, bool) or cache_size < 0:
            raise ValueError("cache_size must be a non-negative integer")
        self.max_results = max_results
        self.cache_size = cache_size
        self._cache = OrderedDict()
        self._connection = None
        self._connections = {}
        self._cache_signature = None
        self._lock = threading.RLock()

    @staticmethod
    def _terms(query):
        # FTS queries use the original word forms; scoring applies the common
        # stemmer separately so computing can match computer without changing
        # the token written into SQLite's full-text index.
        words = re.findall(r"[a-z0-9]+(?:[+#.]\w*)?", str(query).casefold())
        return [word for word in words if word not in _STOP_WORDS]

    @classmethod
    def _match_expression(cls, query, operator="AND"):
        terms = list(dict.fromkeys(cls._terms(query)))
        if not terms:
            return None
        joiner = f" {operator} "
        return joiner.join('"' + term.replace('"', '""') + '"' for term in terms)

    def _db(self, path=None):
        selected = Path(path or self.db_path).expanduser()
        key = str(selected.resolve())
        connection = self._connections.get(key)
        if connection is None:
            uri = selected.resolve().as_uri() + "?mode=ro"
            connection = sqlite3.connect(
                uri, uri=True, timeout=1.0, check_same_thread=False,
                cached_statements=128,
            )
            connection.execute("PRAGMA query_only = ON")
            self._connections[key] = connection
            if selected == self.db_path:
                self._connection = connection
        return connection

    def _database_signature(self):
        """Detect cache creation/replacement so long-running JARVIS sees updates."""
        signature = []
        for path in (self.db_path, *self.fallback_db_paths):
            if path is None:
                continue
            try:
                stat = Path(path).expanduser().stat()
            except OSError:
                continue
            signature.append((str(Path(path).expanduser().resolve()), stat.st_mtime_ns, stat.st_size))
        return tuple(signature)

    def search(self, query):
        if self.db_path is None:
            return []
        key = " ".join(str(query).casefold().split())
        if not key:
            return []
        with self._lock:
            signature = self._database_signature()
            if not signature:
                return []
            if signature != self._cache_signature:
                self._cache.clear()
                self._cache_signature = signature
            if key in self._cache:
                self._cache.move_to_end(key)
                return list(self._cache[key])
            results = self._search_uncached(query)
            if self.cache_size:
                self._cache[key] = tuple(results)
                self._cache.move_to_end(key)
                while len(self._cache) > self.cache_size:
                    self._cache.popitem(last=False)
            return list(results)

    @classmethod
    def _normalized_term(cls, term):
        values = ResearchQueryIntelligence.normalize_terms(str(term))
        return values[0] if values else str(term).casefold()

    @classmethod
    def match_score(cls, query, text):
        query_terms = [cls._normalized_term(x) for x in cls._terms(query)]
        text_terms = [cls._normalized_term(x) for x in cls._terms(text)]
        if not query_terms or not text_terms:
            return 0.0
        matched = 0
        for query_term in query_terms:
            if any(
                ResearchQueryIntelligence.terms_match(query_term, candidate)
                for candidate in text_terms
            ):
                matched += 1
        return matched / len(query_terms)

    @classmethod
    def _prefix_expression(cls, query):
        terms = list(dict.fromkeys(cls._terms(query)))
        fuzzy_terms = [term for term in terms if len(term) >= 7]
        if not fuzzy_terms:
            return None
        selected = fuzzy_terms[0]
        prefix = selected[:-4] if len(selected) >= 11 else selected[:-2]
        if len(prefix) < 4:
            return None
        return '"' + prefix.replace('"', '""') + '"*'

    def _search_uncached(self, query):
        expression = self._match_expression(query, "AND")
        if not expression:
            return []
        rows = []
        database_paths = tuple(dict.fromkeys(
            path for path in (self.db_path, *self.fallback_db_paths)
            if path is not None and Path(path).is_file()
        ))
        for path in database_paths:
            try:
                with self._lock:
                    db = self._db(path)
                    has_wiki = db.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='wiki'"
                    ).fetchone()
                    if has_wiki:
                        params = (expression, str(query).strip(), self.max_results)
                        found = db.execute("""
                            SELECT title, body, bm25(wiki, 10.0, 1.0) AS rank
                            FROM wiki
                            WHERE title MATCH ?
                              AND lower(trim(body)) NOT LIKE '#redirect%'
                            ORDER BY rank
                            LIMIT ?
                        """, (expression, self.max_results)).fetchall()
                        if not found:
                            found = db.execute("""
                                SELECT title, body, bm25(wiki, 10.0, 1.0) AS rank
                                FROM wiki
                                WHERE wiki MATCH ?
                                  AND lower(trim(body)) NOT LIKE '#redirect%'
                                ORDER BY
                                  CASE WHEN lower(trim(title)) = lower(?) THEN 0 ELSE 1 END,
                                  rank
                                LIMIT ?
                            """, params).fetchall()
                        if not found:
                            prefix = self._prefix_expression(query)
                            if prefix:
                                found = db.execute("""
                                    SELECT title, body, bm25(wiki, 10.0, 1.0) AS rank
                                    FROM wiki
                                    WHERE title MATCH ?
                                      AND lower(trim(body)) NOT LIKE '#redirect%'
                                    ORDER BY rank
                                    LIMIT ?
                                """, (prefix, self.max_results)).fetchall()
                        if not found and len(self._terms(query)) > 1:
                            fallback = self._match_expression(query, "OR")
                            found = db.execute("""
                                SELECT title, body, bm25(wiki, 10.0, 1.0) AS rank
                                FROM wiki
                                WHERE wiki MATCH ?
                                  AND lower(trim(body)) NOT LIKE '#redirect%'
                                ORDER BY rank
                                LIMIT ?
                            """, (fallback, self.max_results)).fetchall()
                        rows.extend((title, body, rank, "wikipedia") for title, body, rank in found)

                    # Crossref contributes bibliographic metadata only; no
                    # publisher/author abstracts are copied into the cache.
                    if Path(path).resolve() == Path(self.db_path).resolve():
                        has_crossref = db.execute(
                            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='crossref_search'"
                        ).fetchone()
                        if has_crossref:
                            crossref_rows = db.execute("""
                                SELECT doi, title, authors, container_title, publisher,
                                       work_type, publication_year,
                                       bm25(crossref_search) AS rank
                                FROM crossref_search
                                WHERE crossref_search MATCH ?
                                ORDER BY rank
                                LIMIT ?
                            """, (expression, self.max_results)).fetchall()
                            for doi, title, authors, journal, publisher, work_type, year, rank in crossref_rows:
                                details = []
                                if authors:
                                    details.append("Authors: " + str(authors))
                                if journal:
                                    details.append("Journal: " + str(journal))
                                if year:
                                    details.append("Year: " + str(year))
                                if publisher:
                                    details.append("Publisher: " + str(publisher))
                                if work_type:
                                    details.append("Type: " + str(work_type))
                                details.append("DOI: " + str(doi))
                                rows.append((title, ". ".join(details), rank, "crossref"))

                    # Wikidata records are stored only in JARVIS's private
                    # knowledge cache, never in the legacy SEIA database.
                    if Path(path).resolve() == Path(self.db_path).resolve():
                        has_wikidata = db.execute(
                            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='wikidata_search'"
                        ).fetchone()
                        if has_wikidata:
                            entity_rows = db.execute("""
                                SELECT label, description, aliases,
                                       bm25(wikidata_search) AS rank
                                FROM wikidata_search
                                WHERE wikidata_search MATCH ?
                                ORDER BY rank
                                LIMIT ?
                            """, (expression, self.max_results)).fetchall()
                            for label, description, aliases, rank in entity_rows:
                                body = str(description or "").strip()
                                aliases = str(aliases or "").strip()
                                if aliases:
                                    body = (body + " " + aliases).strip()
                                rows.append((label, body, rank, "wikidata"))
            except (sqlite3.Error, OSError):
                # One unavailable/corrupt optional cache must not block the
                # other local sources from answering.
                continue

        results = []
        for title, body, _rank, source in rows:
            if not title or not body:
                continue
            if ResearchQueryIntelligence.title_scope_mismatch(query, str(title)):
                continue
            title_score = self.match_score(query, str(title))
            body_score = self.match_score(query, str(body)[:7000])
            score = max(title_score, body_score * 0.55)
            threshold = 0.50 if source in {"wikidata", "crossref"} else 0.55
            if score < threshold:
                continue
            results.append((
                float(score), float(title_score), str(title), str(body), source
            ))

        results.sort(key=lambda item: (
            -item[1], -item[0], 0 if item[4] == "wikipedia" else 1,
            len(item[2]), item[2].casefold()
        ))
        unique = []
        seen_titles = set()
        for score, _title_score, title, body, source in results:
            key = title.casefold().strip()
            if key in seen_titles:
                continue
            seen_titles.add(key)
            unique.append(WikipediaArticle(title, body, score, source))
            if len(unique) >= self.max_results:
                break
        return unique

    def close(self):
        with self._lock:
            for connection in tuple(self._connections.values()):
                try:
                    connection.close()
                except sqlite3.Error:
                    pass
            self._connections.clear()
            self._connection = None
            self._cache.clear()
            self._cache_signature = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    @staticmethod
    def answer(article, query, max_sentences=3, answer_mode="normal"):
        """Return a concise answer from a local Wikipedia or Wikidata record."""
        if getattr(article, "source", "wikipedia") in {"wikidata", "crossref"}:
            description = str(article.body or "").strip()
            if not description:
                return None
            if getattr(article, "source", "") == "crossref":
                return f"Scholarly record: {article.title}. {description}"
            return f"{article.title}: {description}"
        if answer_mode == "normal":
            formatted = build_extractive_answer(
                [article.body], query, "normal", title=article.title
            )
            if not formatted.text:
                return None
            return (
                f"From the local Simple English Wikipedia article '{article.title}':\n\n"
                + formatted.text
            )

        formatted = build_extractive_answer(
            [article.body], query, answer_mode, title=article.title
        )
        if not formatted.text:
            return None
        return (
            f"From the local Simple English Wikipedia article '{article.title}':\n\n"
            + formatted.text
        )
