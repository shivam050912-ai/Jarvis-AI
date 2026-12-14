"""Transparent publisher-metadata signals for ranking and result display.

These heuristics do not establish that a page is true or trustworthy. They
only expose limited, observable signals (transport, domain namespace and
publication metadata) so they can be considered alongside evidence quality.
"""
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class SourceProfile:
    source_type: str
    metadata_completeness: float
    signals: tuple = ()
    limitations: tuple = ()


class SourceQualityEvaluator:
    def evaluate(self, url, title="", author="", published_at="",
                 modified_at="", description=""):
        if not isinstance(url, str) or not url.strip():
            raise ValueError("Source URL is required")
        parsed = urlsplit(url)
        host = (parsed.hostname or "").casefold().rstrip(".")
        labels = tuple(part for part in host.split(".") if part)

        signals = []
        if parsed.scheme.casefold() == "https":
            signals.append("HTTPS transport")

        if "gov" in labels:
            source_type = "government-domain signal"
            signals.append("government namespace")
        elif "edu" in labels or "ac" in labels:
            source_type = "education-domain signal"
            signals.append("education namespace")
        elif labels and labels[-1] == "int":
            source_type = "international-organization domain signal"
            signals.append(".int namespace")
        else:
            source_type = "general web domain"

        metadata_fields = (title, author, published_at or modified_at, description)
        present = sum(isinstance(value, str) and bool(value.strip()) for value in metadata_fields)
        completeness = present / len(metadata_fields)
        if author:
            signals.append("author metadata present")
        if published_at:
            signals.append("publication date metadata present")
        elif modified_at:
            signals.append("modified date metadata present")
        if description:
            signals.append("description metadata present")

        return SourceProfile(
            source_type=source_type,
            metadata_completeness=round(completeness, 2),
            signals=tuple(signals),
            limitations=(
                "Domain and metadata signals are not proof of factual accuracy.",
                "Publisher ownership and editorial independence have not been independently verified.",
            ),
        )
