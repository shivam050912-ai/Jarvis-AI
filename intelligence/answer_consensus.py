"""Conservative answer-equivalence and source-consensus helpers.

This module deliberately prefers abstention over merging claims that may differ.
It is deterministic and dependency-free; it is not a substitute for semantic entailment.
"""
from collections import defaultdict
from dataclasses import dataclass
from urllib.parse import urlsplit
import re


_NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3",
    "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ten": "10", "eleven": "11",
    "twelve": "12", "thirteen": "13", "fourteen": "14",
    "fifteen": "15", "sixteen": "16", "seventeen": "17",
    "eighteen": "18", "nineteen": "19", "twenty": "20",
    "thirty": "30", "forty": "40", "fifty": "50",
    "sixty": "60", "seventy": "70", "eighty": "80",
    "ninety": "90",
}
_ROMAN = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5",
          "VI": "6", "VII": "7", "VIII": "8", "IX": "9", "X": "10"}
_STOP = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been",
    "being", "of", "to", "in", "on", "at", "by", "for", "from",
    "and", "or", "that", "which", "who", "with", "as", "this",
    "it", "its", "into", "their", "they", "them", "these", "those",
}
_SYNONYMS = {
    "makes": "make", "making": "make", "produces": "produce",
    "produced": "produce", "producing": "produce", "converts": "convert",
    "converted": "convert", "converting": "convert", "utilizes": "use",
    "utilize": "use", "uses": "use", "using": "use",
}


@dataclass(frozen=True)
class ConsensusGroup:
    text: str
    source_urls: tuple
    domains: tuple
    normalized_tokens: frozenset

    @property
    def votes(self):
        return len(self.domains)


@dataclass(frozen=True)
class ConsensusDecision:
    winner: object = None
    groups: tuple = ()
    tied: bool = False
    reason: str = ""


class AnswerConsensus:
    """Group equivalent statements and count unique source domains."""
    SIMILARITY_THRESHOLD = 0.86
    MIN_SHARED_TERMS = 4

    @staticmethod
    def _domain(url):
        try:
            host = (urlsplit(str(url)).hostname or "").lower()
            if host.startswith("www."):
                host = host[4:]
            return host
        except ValueError:
            return ""

    @classmethod
    def normalize_tokens(cls, text):
        if not isinstance(text, str):
            return frozenset()
        # Convert explicit uppercase Roman numerals before case folding.
        text = re.sub(
            r"(?<![A-Za-z])(?:VIII|VII|VI|IV|III|II|IX|V|X|I)(?![A-Za-z])",
            lambda m: _ROMAN.get(m.group(0), m.group(0)), text,
        )
        words = re.findall(r"[a-z]+|\d+(?:\.\d+)?", text.casefold())
        normalized = set()
        for word in words:
            word = _NUMBER_WORDS.get(word, word)
            word = _SYNONYMS.get(word, word)
            if word not in _STOP:
                normalized.add(word)
        return frozenset(normalized)

    @classmethod
    def equivalent(cls, first, second):
        a = cls.normalize_tokens(first)
        b = cls.normalize_tokens(second)
        if not a or not b:
            return False
        if a == b:
            return True
        # Preserve negation and all numeric values: disagreement is not equivalence.
        if (a & {"not", "never", "no", "without"}) != (b & {"not", "never", "no", "without"}):
            return False
        nums_a = {x for x in a if x.isdigit() or re.fullmatch(r"\d+\.\d+", x)}
        nums_b = {x for x in b if x.isdigit() or re.fullmatch(r"\d+\.\d+", x)}
        if nums_a != nums_b:
            return False
        shared = len(a & b)
        if shared < cls.MIN_SHARED_TERMS:
            return False
        return shared / len(a | b) >= cls.SIMILARITY_THRESHOLD

    @classmethod
    def group(cls, findings):
        groups = []
        for finding in findings:
            text = str(getattr(finding, "text", "")).strip()
            if not text:
                continue
            urls = tuple(getattr(finding, "canonical_urls", ()) or getattr(finding, "source_urls", ()))
            domains = {cls._domain(url) for url in urls}
            domains.discard("")
            tokens = cls.normalize_tokens(text)
            target = next((g for g in groups if cls.equivalent(text, g["text"])), None)
            if target is None:
                target = {"text": text, "urls": [], "domains": set(), "tokens": tokens}
                groups.append(target)
            for url in urls:
                if url and url not in target["urls"]:
                    target["urls"].append(url)
            target["domains"].update(domains)
        return tuple(sorted((
            ConsensusGroup(item["text"], tuple(item["urls"]), tuple(sorted(item["domains"])), item["tokens"])
            for item in groups
        ), key=lambda group: (-group.votes, group.text.casefold())))

    @classmethod
    def decide(cls, findings, query=""):
        groups = cls.group(findings)
        if not groups:
            return ConsensusDecision(reason="No answer candidates were extracted.")
        qtokens = cls.normalize_tokens(query)
        if qtokens:
            relevant = [g for g in groups if len(qtokens & g.normalized_tokens) >= min(2, len(qtokens))]
            if relevant:
                groups = tuple(relevant)
        all_domains = set()
        for group in groups:
            all_domains.update(group.domains)
        total_domains = len(all_domains)

        if not groups or total_domains == 0:
            return ConsensusDecision(None, groups, reason="No source domains could be established.")

        first = groups[0]
        if first.votes >= 2 and first.votes > total_domains / 2:
            return ConsensusDecision(
                first, groups,
                reason="The leading equivalent answer has a strict majority of distinct source domains.",
            )

        if len(groups) > 1 and first.votes == groups[1].votes:
            return ConsensusDecision(
                None, groups, tied=True,
                reason="Sources are tied; no majority answer is selected.",
            )
        return ConsensusDecision(
            None, groups,
            reason="No answer group has a strict majority of all relevant source domains.",
        )
