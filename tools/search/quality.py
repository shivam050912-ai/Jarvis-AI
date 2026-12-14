from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from difflib import SequenceMatcher
import re

from intelligence.research_intelligence import ResearchQueryIntelligence


class SearchQuality:


    def __init__(self, min_score=0.60):
        if isinstance(min_score, bool) or not isinstance(min_score, (int, float)) or not 0 <= min_score <= 1:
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
        tracking_keys = {
            "gclid", "dclid", "fbclid", "msclkid", "yclid",
            "mc_cid", "mc_eid", "ref_src", "ref_url",
        }
        query_pairs = [
            (key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
            if key.casefold() not in tracking_keys
            and not key.casefold().startswith("utm_")
        ]
        query_pairs.sort(key=lambda pair: (pair[0].casefold(), pair[1]))
        query = urlencode(query_pairs, doseq=True)

        return urlunsplit((scheme, host, path, query, ""))

    def score(self, query, text):
        query_words = self._normalized_words(query)
        text_words = self._normalized_words(text)

        if not query_words or not text_words:
            return 0.0

        overlap = len(query_words & text_words)
        precision = overlap / len(text_words)
        recall = overlap / len(query_words)

        if precision + recall == 0:
            return 0.0

        return 2 * precision * recall / (precision + recall)

    @classmethod
    def _normalized_words(cls, text):
        words = ResearchQueryIntelligence.normalize_terms(text)
        return set(words)

    @classmethod
    def _coverage(cls, query_words, text):
        text_words = cls._normalized_words(text)
        if not query_words:
            return 0.0
        matched = sum(
            any(ResearchQueryIntelligence.terms_match(term, candidate)
                for candidate in text_words)
            for term in query_words
        )
        return matched / len(query_words)

    @staticmethod
    def _body_sentence_coverage(query_words, body):
        if not query_words or not isinstance(body, str) or not body.strip():
            return 0.0
        best = 0.0
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", body):
            if SearchQuality._normalized_words(sentence):
                best = max(
                    best,
                    SearchQuality._coverage(query_words, sentence),
                )
        return best

    @classmethod
    def _sequence(cls, text):
        return list(ResearchQueryIntelligence.normalize_terms(text))

    @classmethod
    def _phrase_score(cls, query, text):
        query_terms = cls._sequence(query)
        text_terms = cls._sequence(text)
        if not query_terms or len(query_terms) > len(text_terms):
            return 0.0
        width = len(query_terms)
        return 1.0 if any(
            text_terms[index:index + width] == query_terms
            for index in range(len(text_terms) - width + 1)
        ) else 0.0

    @classmethod
    def _proximity_score(cls, query_words, text):
        terms = cls._sequence(text)
        required = set(query_words)
        if not required or not terms:
            return 0.0
        best_span = None
        for left in range(len(terms)):
            found = set()
            for right in range(left, len(terms)):
                if terms[right] in required:
                    found.add(terms[right])
                if found == required:
                    span = right - left + 1
                    best_span = span if best_span is None else min(best_span, span)
                    break
        if best_span is None:
            return 0.0
        return min(1.0, len(required) / best_span)

    def evaluate_text(self, query, title="", snippet="", body="", require_body_evidence=False):
        """Require the topic terms to co-occur in one metadata field or body sentence.

        Whole-page keyword counts are unsafe: an unrelated long page can
        mention one query word somewhere and pass. Sentence-level coverage
        prevents a single incidental word (for example "building") from
        justifying a paragraph about JavaScript closures.
        """
        query_words = self._normalized_words(query)
        valid_query = bool(query_words)
        scope_mismatch = ResearchQueryIntelligence.title_scope_mismatch(query, title)
        title_score = self._coverage(query_words, title)
        snippet_score = self._coverage(query_words, snippet)
        # Title and snippet are separate evidence fields. Combining their
        # token sets lets an unrelated title plus a generic snippet appear to
        # cover a complete topic even when neither field does.
        body_score = self._body_sentence_coverage(query_words, body)
        phrase_title = self._phrase_score(query, title)
        phrase_snippet = self._phrase_score(query, snippet)
        phrase_body = max((self._phrase_score(query, sentence) for sentence in
                           re.split(r"(?<=[.!?])\s+|\n+", body)), default=0.0)
        proximity = max(
            self._proximity_score(query_words, title),
            self._proximity_score(query_words, snippet),
            self._proximity_score(query_words, body),
        )

        if len(query_words) == 1:
            required_coverage = 1.0
        elif len(query_words) == 2:
            required_coverage = 0.75
        else:
            required_coverage = 0.67

        best_coverage = max(title_score, snippet_score, body_score)
        base_relevance = max(
            body_score * 0.90,
            snippet_score * 0.78,
            title_score * 0.62 + snippet_score * 0.38,
        )
        phrase_bonus = max(phrase_title, phrase_snippet, phrase_body) * 0.12
        proximity_bonus = proximity * 0.06
        relevance = min(1.0, base_relevance + phrase_bonus + proximity_bonus)
        body_evidence = body_score >= required_coverage
        if (
            require_body_evidence
            and not body_evidence
            and len(query_words) > 1
            and body_score > 0.0
            and snippet_score >= required_coverage
        ):
            # Permit a complete search excerpt to resolve a multi-word name
            # when the fetched body independently confirms at least one part
            # of that name (for example, "Einstein" on an Albert Einstein page).
            body_evidence = True

        relevant = (
            valid_query
            and not scope_mismatch
            and best_coverage >= required_coverage
            and relevance >= self.min_score
            and (not require_body_evidence or body_evidence)
        )



        return {
            "title_score": title_score,
            "snippet_score": snippet_score,
            "body_score": body_score,
            "phrase_title_score": phrase_title,
            "phrase_snippet_score": phrase_snippet,
            "phrase_body_score": phrase_body,
            "proximity_score": proximity,
            "metadata_score": max(title_score, snippet_score),
            "scope_mismatch": scope_mismatch,
            "body_evidence_required": bool(require_body_evidence),
            "best_coverage": best_coverage,
            "required_coverage": required_coverage,
            "relevance": relevance,
            "relevant": relevant,
        }


    @classmethod
    def are_near_duplicates(cls, first, second):
        """Identify likely syndicated copies without relying on URL identity.

        A match requires substantial title and snippet agreement, or very
        high combined text overlap. Short/generic titles alone never collapse
        otherwise distinct pages.
        """
        def tokens(result):
            title = cls._normalized_words(getattr(result, "title", ""))
            snippet = cls._normalized_words(getattr(result, "snippet", ""))
            return title, snippet, title | snippet

        first_title, first_snippet, first_all = tokens(first)
        second_title, second_snippet, second_all = tokens(second)
        if len(first_all) < 8 or len(second_all) < 8:
            return False

        def jaccard(left, right):
            union = left | right
            return len(left & right) / len(union) if union else 0.0

        title_overlap = jaccard(first_title, second_title)
        snippet_overlap = jaccard(first_snippet, second_snippet)
        combined_overlap = jaccard(first_all, second_all)
        if (len(first_title) >= 3 and len(second_title) >= 3
                and title_overlap >= 0.90 and snippet_overlap >= 0.78):
            return True
        if min(len(first_all), len(second_all)) >= 12 and combined_overlap >= 0.92:
            return True
        # Token-set overlap can miss small word-order changes in syndicated
        # excerpts, so use a strict sequence fallback only for long text.
        first_text = " ".join(sorted(first_all))
        second_text = " ".join(sorted(second_all))
        return SequenceMatcher(None, first_text, second_text).ratio() >= 0.96

    def evaluate(self, query, result):
        valid_url = self.validate_url(result.url)
        text_evaluation = self.evaluate_text(
            query, result.title, result.snippet
        )
        scope_mismatch = ResearchQueryIntelligence.title_scope_mismatch(
            query, result.title
        )
        operators = ResearchQueryIntelligence.extract_search_operators(query)
        parsed = urlsplit(result.url) if valid_url else None
        hostname = (parsed.hostname or "").casefold() if parsed else ""
        path = (parsed.path or "").casefold() if parsed else ""
        title_words = self._normalized_words(result.title)
        snippet_words = self._normalized_words(result.snippet)
        url_words = self._normalized_words((hostname + " " + path).replace(".", " ").replace("/", " "))
        excluded_terms = ResearchQueryIntelligence.negative_terms(query)
        excluded_matches = tuple(
            term for term in excluded_terms
            if self._normalized_words(term) & (title_words | snippet_words)
        )
        operator_failures = []
        for name, value in operators:
            folded = value.casefold().strip()
            if name == "site":
                domain = folded.lstrip(".")
                if domain and not (hostname == domain or hostname.endswith("." + domain)):
                    operator_failures.append(name)
            elif name == "filetype":
                extension = "." + folded.lstrip(".")
                if extension != "." and not path.endswith(extension):
                    operator_failures.append(name)
            elif name in {"intitle", "allintitle"}:
                required = set(self._normalized_words(value))
                if required and not required.issubset(title_words):
                    operator_failures.append(name)
            elif name in {"intext", "allintext"}:
                required = set(self._normalized_words(value))
                if required and not required.issubset(snippet_words):
                    operator_failures.append(name)
            elif name in {"inurl", "allinurl"}:
                required = set(self._normalized_words(value))
                if required and not required.issubset(url_words):
                    operator_failures.append(name)

        operator_match = not operator_failures and not excluded_matches
        return {
            "valid_url": valid_url,
            "normalized_url": (
                self.normalize_url(result.url)
                if valid_url else None
            ),
            "scope_mismatch": scope_mismatch,
            "excluded_terms": excluded_matches,
            "operator_failures": tuple(operator_failures),
            **text_evaluation,
            "relevant": (
                valid_url and not scope_mismatch and operator_match
                and text_evaluation["relevant"]
            ),
        }
