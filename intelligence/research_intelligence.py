"""Generic query analysis and bounded search expansion.

This module contains language-level rules only. It deliberately has no
per-topic answer map, entity allow-list, or hand-authored query templates for
individual subjects. Meaning is inferred from the user's wording and then
validated against retrieved documents.
"""
from dataclasses import dataclass
from difflib import SequenceMatcher
import re


_TOKEN = re.compile(r"[a-z0-9]+(?:[+#.][a-z0-9]+)*", re.I)
_STOP = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been",
    "being", "what", "which", "who", "where", "when", "why", "how",
    "do", "does", "did", "can", "could", "would", "should", "of",
    "to", "in", "on", "at", "by", "for", "from", "and", "or",
    "about", "into", "with", "as", "it", "its", "this", "that",
    "these", "those", "please", "tell", "me", "explain", "define",
    "meaning", "mean", "know", "you", "your", "i", "we", "my",
    "full", "form", "stand", "stands", "work", "works", "operate",
    "operates", "overview", "definition", "official", "current", "latest",
    "information", "info", "page", "website", "record", "guide",
    "introduction", "intro", "compare", "comparison", "difference",
    "differences", "between", "versus", "vs", "using", "based",
}
_SEARCH_OPERATOR = re.compile(
    r"(?<!\S)(?P<name>site|filetype|inurl|allinurl|intitle|allintitle|"
    r"intext|allintext|before|after|related|cache):"
    r"(?:\"(?P<quoted>[^\"]+)\"|(?P<value>\S+))", re.I,
)
_NEGATIVE_TERM = re.compile(r"(?<!\S)-(?P<value>\S+)")
_PAGE_TYPE_TERMS = {
    "wikipedia", "encyclopedia", "official", "overview", "definition",
    "guide", "reference", "about", "profile", "biography", "explained",
    "meaning", "website", "webpage", "home", "homepage", "facts",
    "page", "description", "metadata", "abstract", "summary",
}
_PREFIXES = (
    "what is the full form of ", "what is full form of ", "which is ",
    "what's the full form of ", "whats the full form of ",
    "full form of ", "what do you mean by ", "what is ", "what are ",
    "what was ", "what were ", "who is ", "who are ", "who was ", "who were ",
    "where is ", "where are ", "when is ", "when was ", "when did ",
    "why is ", "why are ", "why does ", "why do ", "how is ",
    "how are ", "how does ", "how do ", "how to use ", "how to ",
    "define ", "meaning of ", "tell me about ", "describe ", "explain ",
)


@dataclass(frozen=True)
class QueryProfile:
    original: str
    topic: str
    terms: tuple
    kind: str
    search_queries: tuple
    requires_clarification: bool = False
    clarification: str = ""
    is_greeting: bool = False
    is_gibberish: bool = False
    freshness_sensitive: bool = False


class ResearchQueryIntelligence:
    """Convert natural-language queries into bounded, topic-preserving searches."""

    MAX_SEARCH_QUERIES = 4
    POLARITY_PREFIXES = (
        "non", "anti", "dis", "un", "in", "im", "il", "ir", "de", "a", "an"
    )

    @classmethod
    def polarity_conflict(cls, first, second):
        a, b = str(first).casefold(), str(second).casefold()
        for prefixed, base in ((a, b), (b, a)):
            for prefix in cls.POLARITY_PREFIXES:
                if prefixed.startswith(prefix) and prefixed[len(prefix):] == base:
                    return True
        return False

    @classmethod
    def terms_match(cls, first, second):
        a, b = str(first).casefold(), str(second).casefold()
        if a == b:
            return True
        if cls.polarity_conflict(a, b):
            return False
        if min(len(a), len(b)) < 7:
            return False
        ratio = SequenceMatcher(None, a, b).ratio()
        return (
            a[:1] == b[:1]
            and ratio >= 0.75
            and abs(len(a) - len(b)) <= 2
        )

    @classmethod
    def is_likely_gibberish(cls, topic):
        raw_terms = _TOKEN.findall(str(topic).casefold())
        if len(raw_terms) != 1:
            return False
        word = raw_terms[0]
        # Assess the original token, before stemming; do not reject short
        # acronyms or pronounceable vocabulary as nonsense.
        if len(word) < 5 or re.search(r"[aeiouy]", word):
            return False
        return True

    @staticmethod
    def extract_search_operators(text):
        operators = []
        for match in _SEARCH_OPERATOR.finditer(str(text)):
            value = match.group("quoted") or match.group("value") or ""
            operators.append((match.group("name").casefold(), value.strip('"')))
        return tuple(operators)

    @staticmethod
    def negative_terms(text):
        return tuple(
            match.group("value").casefold().strip('"')
            for match in _NEGATIVE_TERM.finditer(str(text))
            if match.group("value")
        )

    @classmethod
    def strip_search_operators(cls, text):
        def replace_operator(match):
            name = match.group("name").casefold()
            value = match.group("quoted") or match.group("value") or ""
            # Field-scoped operators contain meaningful search words. Keep
            # those words for relevance scoring while providers receive the
            # untouched operator syntax.
            if name in {"intitle", "allintitle", "intext", "allintext", "inurl", "allinurl"}:
                return " " + value.strip('"') + " "
            return " "

        value = _SEARCH_OPERATOR.sub(replace_operator, str(text))
        value = _NEGATIVE_TERM.sub(" ", value)
        return " ".join(value.split())

    @classmethod
    def has_search_operators(cls, text):
        return bool(_SEARCH_OPERATOR.search(str(text)))

    @classmethod
    def normalize_terms(cls, text):
        terms = []
        lexical_text = cls.strip_search_operators(text)
        for token in _TOKEN.findall(lexical_text.casefold()):
            if token in _STOP or len(token) == 1:
                continue
            if len(token) > 5 and token.endswith("ies"):
                token = token[:-3] + "y"
            elif (len(token) > 4 and token.endswith("s")
                  and not token.endswith(("ss", "sis", "us", "is"))):
                token = token[:-1]
            if len(token) > 6 and token.endswith("ing"):
                token = token[:-3]
                if len(token) > 2 and token[-1] == token[-2]:
                    token = token[:-1]
            elif len(token) > 7 and token.endswith("er"):
                token = token[:-2]
            elif len(token) > 6 and token.endswith("ed"):
                token = token[:-2]
            if token not in terms:
                terms.append(token)
        return tuple(terms)

    @staticmethod
    def _clean(text):
        return " ".join(str(text).strip().split()).strip(" \t\r\n.,!?;:")

    @classmethod
    def extract_topic(cls, query):
        value = cls._clean(query)
        folded = value.casefold()
        for prefix in _PREFIXES:
            if folded.startswith(prefix):
                value = value[len(prefix):]
                break
        value = re.sub(r"^(?:the|a|an)\s+", "", value, flags=re.I)
        value = re.sub(r"^(?:please|can you|could you|would you)\s+", "", value, flags=re.I)
        value = re.sub(r"\s+(?:please|for me)$", "", value, flags=re.I)
        return cls._clean(value)

    @staticmethod
    def is_greeting(query):
        value = " ".join(str(query).casefold().strip().split()).strip(" .!?,")
        return bool(re.fullmatch(
            r"(?:hello|hi|hey|hullo)"
            r"(?:\s+(?:jarvis|[a-z][a-z'-]*))?"
            r"(?:\s+(?:what'?s up|how are you|good morning|good afternoon|good evening))?",
            value,
        ))

    @classmethod
    def _search_queries(cls, topic, original="", person_lookup=False):
        if not topic:
            return ()
        folded = str(original).casefold()
        candidates = [original or topic, topic]
        if person_lookup:
            candidates.extend((
                f"{topic} biography",
                f"{topic} life and work",
                f"who is {topic}",
            ))
        elif re.match(r"^(?:what\s+(?:is|are|was|were)|define|meaning\s+of)\b", folded):
            candidates.extend((f"{topic} definition", f"{topic} explained"))
        elif re.match(r"^why\b", folded):
            candidates.extend((f"why {topic}", f"{topic} causes and explanation"))
        elif re.match(r"^how\b", folded):
            candidates.extend((f"how {topic} works", f"{topic} guide"))
        elif re.match(r"^(?:compare|difference\s+between)\b", folded):
            candidates.extend((f"{topic} comparison", f"differences and similarities {topic}"))
        elif re.search(r"\b(?:latest|current|today|recent|news|price|version)\b", folded):
            candidates.extend((f"{topic} latest", f"{topic} current information"))
        else:
            candidates.extend((f"{topic} overview", f"{topic} guide"))

        result = []
        seen = set()
        for candidate in candidates:
            clean = cls._clean(candidate)
            key = clean.casefold()
            if clean and key not in seen:
                seen.add(key)
                result.append(clean)
            if len(result) >= cls.MAX_SEARCH_QUERIES:
                break
        return tuple(result)

    def analyze(self, query):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Research query cannot be empty")
        original = self._clean(query)
        if self.is_greeting(original):
            return QueryProfile(
                original, "", (), "greeting", (), clarification="This is a greeting, not a web-research question.",
                is_greeting=True,
            )

        topic = self.extract_topic(original)
        terms = self.normalize_terms(topic)
        if self.is_likely_gibberish(topic):
            return QueryProfile(
                original, topic, terms, "unrecognized", (),
                is_gibberish=True,
                clarification=(
                    f"I couldn't recognize '{topic}' as a clear topic. "
                    "Please check the spelling or add context."
                ),
            )

        folded = original.casefold()
        if re.match(r"^(?:compare|difference between)\b", folded):
            kind = "comparison"
        elif re.match(r"^(?:research|deep research|investigate)\b", folded):
            kind = "broad_research"
        elif re.match(r"^(?:what|who|where|when|why|how|which|define|meaning)\b", folded):
            kind = "question"
        else:
            kind = "topic"

        freshness = bool(re.search(
            r"\b(current|currently|latest|today|tonight|now|recent|recently|newest|"
            r"up.to.date|as.of|this.year|price|weather|news|score|schedule|"
            r"exchange.rate|stock.price|version|ranking|ranked|world.record)\b",
            folded,
        ))
        person_lookup = bool(re.match(r"^who\s+(?:was|is|were|are)\s+", original, re.I))
        search_queries = (original,) if self.has_search_operators(original) else (
            self._search_queries(topic, original, person_lookup)
        )
        return QueryProfile(
            original=original,
            topic=topic,
            terms=terms,
            kind=kind,
            search_queries=search_queries,
            freshness_sensitive=freshness,
        )

    @classmethod
    def evidence_matches(cls, query, text, title=""):
        if not isinstance(text, str) or not text.strip():
            return False
        profile = cls().analyze(query)
        if profile.is_gibberish or not profile.terms:
            return False
        if cls.title_scope_mismatch(query, title):
            return False
        terms = set(profile.terms)
        title_terms = set(cls.normalize_terms(title))
        if len(terms) == 1 and title_terms:
            extra_title_terms = title_terms - terms - _PAGE_TYPE_TERMS
            if extra_title_terms:
                return False
        evidence_terms = set(cls.normalize_terms(text))
        matched = sum(
            any(cls.terms_match(term, evidence) for evidence in evidence_terms)
            for term in terms
        )
        coverage = matched / max(1, len(terms))
        required = 1.0 if len(terms) <= 2 else 0.67
        return coverage >= required

    @classmethod
    def title_scope_mismatch(cls, query, title):
        query_text = str(query).casefold().strip()
        title_text = str(title).casefold().strip()
        if re.match(r"^list\s+of\b", title_text) and not re.search(r"\b(?:list|lists|all)\b", query_text):
            return True
        query_terms = set(cls.normalize_terms(query))
        title_terms = set(cls.normalize_terms(title))
        for query_term in query_terms:
            for title_term in title_terms:
                if cls.polarity_conflict(query_term, title_term):
                    return True
        return False
