import re
from dataclasses import dataclass

from intelligence.claims import ClaimNormalizer
from intelligence.verification import (
    SUPPORTS,
    CONTRADICTS,
    MENTIONS,
    UNCLEAR,
)
from memory.text import tokenize


@dataclass(frozen=True)
class EvidenceMatch:
    evidence_id: int
    stance: str
    overlap: float
    rationale: str


class EvidenceMatcher:
    METHOD_VERSION = "lexical-v2"
    NEGATION_PATTERN = re.compile(
        r"\b(?:not|never|no|without|cannot|neither|nor)\b"
        r"|\b[a-z]+n['’]t\b",
        re.IGNORECASE,
    )
    NEGATION_WORDS = {
        "not", "never", "no", "without",
        "cannot", "neither", "nor",
    }
    QUALIFIER_WORDS = {
        "always", "sometimes", "generally", "usually",
        "often", "rarely", "partly", "partially",
        "necessarily", "exclusively", "only", "just",
        "entirely", "fully", "completely", "possibly",
        "perhaps", "maybe", "likely", "unlikely",
        "probably", "typically", "primarily", "mostly",
        "occasionally",
    }

    def __init__(self, normalizer=None):
        self.normalizer = (
            normalizer if normalizer is not None
            else ClaimNormalizer()
        )

    def _negated(self, text):
        return bool(self.NEGATION_PATTERN.search(text))

    def _words(self, text):
        normalized = self.normalizer.normalize(text).normalized_text
        return tokenize(normalized) - self.NEGATION_WORDS

    def match(self, claim, evidence):
        normalized = self.normalizer.normalize(claim)

        if not isinstance(evidence, dict):
            raise TypeError("Evidence must be a dictionary")

        evidence_text = evidence.get("text")
        if not isinstance(evidence_text, str):
            raise TypeError("Evidence text must be a string")

        if not evidence_text.strip():
            raise ValueError("Evidence text cannot be empty")

        evidence_id = evidence.get("id", 0)
        if (
            not isinstance(evidence_id, int)
            or isinstance(evidence_id, bool)
            or evidence_id < 0
        ):
            raise ValueError("Invalid evidence ID")

        claim_words = self._words(normalized.normalized_text)
        evidence_words = self._words(evidence_text)

        if not claim_words:
            raise ValueError("Claim has no meaningful words")

        overlap_words = claim_words & evidence_words
        overlap = len(overlap_words) / len(claim_words)

        claim_negated = self._negated(normalized.normalized_text)
        evidence_negated = self._negated(evidence_text)
        added_qualifiers = (
            evidence_words & self.QUALIFIER_WORDS
        ) - claim_words

        if (
            claim_words == evidence_words
            and claim_negated != evidence_negated
            and not added_qualifiers
        ):
            stance = CONTRADICTS
            rationale = (
                "The meaningful wording matches, but explicit "
                "negation differs."
            )

        elif (
            claim_words.issubset(evidence_words)
            and claim_negated == evidence_negated
            and not added_qualifiers
        ):
            stance = SUPPORTS
            rationale = (
                "All meaningful claim words occur in the evidence "
                "with matching negation."
            )

        elif len(overlap_words) >= 2 and overlap >= 0.5:
            stance = MENTIONS
            rationale = (
                "The evidence shares substantial claim vocabulary "
                "but does not establish the full claim."
            )

        else:
            stance = UNCLEAR
            rationale = (
                "Lexical overlap is insufficient to determine "
                "the evidence relationship."
            )

        return EvidenceMatch(
            evidence_id=evidence_id,
            stance=stance,
            overlap=overlap,
            rationale=rationale,
        )

    def match_many(self, claim, evidence_records):
        try:
            records = tuple(evidence_records)
        except TypeError as exc:
            raise TypeError("Evidence records must be iterable") from exc

        return tuple(
            self.match(claim, record)
            for record in records
        )
