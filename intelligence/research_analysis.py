from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import re

from intelligence.claims import ClaimNormalizer
from intelligence.evidence_matcher import EvidenceMatcher
from intelligence.verification import CONTRADICTS


@dataclass(frozen=True)
class ResearchClaimEvidence:
    text: str
    normalized_text: str
    fingerprint: str
    occurrences: int
    document_ids: tuple
    source_urls: tuple
    canonical_urls: tuple
    source_independence: str = "unknown"

    @property
    def source_page_count(self):
        return len(self.canonical_urls)

    @property
    def repeated_across_pages(self):
        return self.source_page_count > 1


@dataclass(frozen=True)
class ResearchConflict:
    first_claim: str
    second_claim: str
    first_source_urls: tuple
    second_source_urls: tuple
    rationale: str
    source_independence: str = "unknown"


@dataclass(frozen=True)
class ResearchAnalysis:
    candidate_count: int
    unique_claim_count: int
    claims: tuple = field(default_factory=tuple)
    repeated_claims: tuple = field(default_factory=tuple)
    contradictions: tuple = field(default_factory=tuple)

    @property
    def repeated_claim_count(self):
        return len(self.repeated_claims)

    @property
    def contradiction_count(self):
        return len(self.contradictions)


class ResearchAnalyzer:
    NUMBER_PATTERN = re.compile(
        r"(?<![A-Za-z0-9])"
        r"[+-]?\d+(?:,\d{3})*(?:\.\d+)?"
        r"(?![A-Za-z0-9])"
    )

    def __init__(self, normalizer=None, matcher=None):
        self.normalizer = (
            normalizer if normalizer is not None
            else ClaimNormalizer()
        )
        self.matcher = (
            matcher if matcher is not None
            else EvidenceMatcher(self.normalizer)
        )

    def _numeric_conflict(self, first_text, second_text):
        first_numbers = tuple(
            self.NUMBER_PATTERN.finditer(first_text)
        )
        second_numbers = tuple(
            self.NUMBER_PATTERN.finditer(second_text)
        )

        if len(first_numbers) != 1 or len(second_numbers) != 1:
            return False

        first_value = first_numbers[0].group().replace(",", "")
        second_value = second_numbers[0].group().replace(",", "")

        try:
            if Decimal(first_value) == Decimal(second_value):
                return False
        except InvalidOperation:
            return False

        first_skeleton = (
            first_text[:first_numbers[0].start()]
            + "<value>"
            + first_text[first_numbers[0].end():]
        )
        second_skeleton = (
            second_text[:second_numbers[0].start()]
            + "<value>"
            + second_text[second_numbers[0].end():]
        )

        first_normalized = self.normalizer.normalize(
            first_skeleton
        ).normalized_text
        second_normalized = self.normalizer.normalize(
            second_skeleton
        ).normalized_text

        return first_normalized == second_normalized

    def analyze(self, report):
        groups = {}
        candidate_count = 0

        for source in report.sources:
            ingestion = source.ingestion_result
            if ingestion is None:
                continue

            processing = getattr(ingestion, "processing", None)
            candidates = getattr(processing, "candidates", ())
            document_id = ingestion.document_id

            for candidate in candidates:
                if not isinstance(candidate.text, str):
                    continue

                normalized = self.normalizer.normalize(
                    candidate.text
                )
                key = normalized.fingerprint

                if key not in groups:
                    groups[key] = {
                        "text": candidate.text.strip(),
                        "normalized_text": normalized.normalized_text,
                        "fingerprint": key,
                        "occurrences": 0,
                        "document_ids": [],
                        "source_urls": [],
                        "canonical_urls": [],
                    }

                group = groups[key]
                group["occurrences"] += 1
                candidate_count += 1

                if document_id not in group["document_ids"]:
                    group["document_ids"].append(document_id)

                if candidate.source_url not in group["source_urls"]:
                    group["source_urls"].append(candidate.source_url)

                if candidate.canonical_url not in group["canonical_urls"]:
                    group["canonical_urls"].append(candidate.canonical_url)

        claims = tuple(
            ResearchClaimEvidence(
                text=item["text"],
                normalized_text=item["normalized_text"],
                fingerprint=item["fingerprint"],
                occurrences=item["occurrences"],
                document_ids=tuple(item["document_ids"]),
                source_urls=tuple(item["source_urls"]),
                canonical_urls=tuple(item["canonical_urls"]),
            )
            for item in sorted(
                groups.values(),
                key=lambda item: (
                    -len(item["canonical_urls"]),
                    item["normalized_text"],
                ),
            )
        )

        repeated = tuple(
            item for item in claims
            if item.repeated_across_pages
        )

        contradictions = []

        for index, first in enumerate(claims):
            first_pages = set(first.canonical_urls)

            for second in claims[index + 1:]:
                second_pages = set(second.canonical_urls)

                if not first_pages.isdisjoint(second_pages):
                    continue

                match = self.matcher.match(
                    first.text,
                    {"id": 0, "text": second.text},
                )

                numeric_conflict = self._numeric_conflict(
                    first.text, second.text
                )

                if match.stance == CONTRADICTS or numeric_conflict:
                    rationale = (
                        match.rationale
                        if match.stance == CONTRADICTS
                        else (
                            "The sentence wording and numeric context "
                            "match, but the single numeric value differs. "
                            "This is a potential numeric or date conflict."
                        )
                    )
                    contradictions.append(
                        ResearchConflict(
                            first_claim=first.text,
                            second_claim=second.text,
                            first_source_urls=first.source_urls,
                            second_source_urls=second.source_urls,
                            rationale=rationale,
                        )
                    )

        return ResearchAnalysis(
            candidate_count=candidate_count,
            unique_claim_count=len(claims),
            claims=claims,
            repeated_claims=repeated,
            contradictions=tuple(contradictions),
        )
