from collections import Counter
from dataclasses import dataclass, field

from intelligence.research_intelligence import ResearchQueryIntelligence


@dataclass(frozen=True)
class ResearchEvidenceFinding:
    kind: str
    text: str
    term: str
    definition: str
    source_urls: tuple
    canonical_urls: tuple
    sections: tuple

    @property
    def source_page_count(self):
        return len(self.canonical_urls)


@dataclass(frozen=True)
class ResearchSynthesis:
    overview: str
    findings: tuple = field(default_factory=tuple)
    conflicts: tuple = field(default_factory=tuple)
    verification_counts: tuple = field(default_factory=tuple)
    limitations: tuple = field(default_factory=tuple)
    evidence_findings: tuple = field(default_factory=tuple)
    omitted_evidence_count: int = 0


class ResearchSynthesizer:
    MAX_EVIDENCE_FINDINGS = 8

    def _evidence_findings(self, sources, query=""):
        groups = {}

        for source in sources:
            ingestion = getattr(source, "ingestion_result", None)
            if ingestion is None:
                continue

            processing = getattr(ingestion, "processing", None)
            candidates = getattr(processing, "candidates", ())

            for candidate in candidates:
                text = getattr(candidate, "text", "")
                if not isinstance(text, str) or not text.strip():
                    continue

                text = " ".join(text.split())
                kind = getattr(candidate, "kind", "evidence")
                if not isinstance(kind, str):
                    kind = "evidence"
                section_title = getattr(candidate, "section_title", "")
                heading_path = getattr(candidate, "heading_path", ())
                if not isinstance(heading_path, (tuple, list)):
                    heading_path = ()
                scoped_title = " ".join(
                    part for part in (str(section_title), *map(str, heading_path))
                    if part
                )
                if query and not ResearchQueryIntelligence.evidence_matches(
                    query, text, scoped_title
                ):
                    continue

                key = (kind.casefold(), text.casefold())
                group = groups.setdefault(key, {
                    "kind": kind,
                    "text": text,
                    "term": getattr(candidate, "term", ""),
                    "definition": getattr(candidate, "definition", ""),
                    "source_urls": [],
                    "canonical_urls": [],
                    "sections": [],
                })

                source_url = getattr(candidate, "source_url", "")
                if not isinstance(source_url, str) or not source_url:
                    source_url = getattr(source, "url", "")
                if source_url and source_url not in group["source_urls"]:
                    group["source_urls"].append(source_url)

                canonical_url = getattr(candidate, "canonical_url", "")
                if not isinstance(canonical_url, str) or not canonical_url:
                    canonical_url = source_url
                if canonical_url and canonical_url not in group["canonical_urls"]:
                    group["canonical_urls"].append(canonical_url)

                section = (section_title, tuple(heading_path))
                if section != ("", ()) and section not in group["sections"]:
                    group["sections"].append(section)

        ordered = sorted(
            groups.values(),
            key=lambda item: (
                -len(item["canonical_urls"]),
                item["kind"].casefold() != "definition",
                item["term"].casefold()
                if isinstance(item["term"], str) else "",
                item["text"].casefold(),
            ),
        )

        findings = tuple(
            ResearchEvidenceFinding(
                kind=item["kind"],
                text=item["text"],
                term=item["term"],
                definition=item["definition"],
                source_urls=tuple(item["source_urls"]),
                canonical_urls=tuple(item["canonical_urls"]),
                sections=tuple(item["sections"]),
            )
            for item in ordered[:self.MAX_EVIDENCE_FINDINGS]
        )

        omitted = max(0, len(ordered) - len(findings))
        return findings, omitted

    def synthesize(self, report):
        analysis = getattr(report, "analysis", None)
        sources = getattr(report, "sources", ())
        verifications = getattr(
            report, "verification_results", ()
        )

        ingested = sum(
            item.ingestion_result is not None
            for item in sources
        )
        failed = sum(bool(item.error) for item in sources)

        claims = getattr(analysis, "claims", ())
        repeated = getattr(analysis, "repeated_claims", ())
        conflicts = getattr(analysis, "contradictions", ())

        counts = Counter()
        errors = 0

        for item in verifications:
            if item.error:
                errors += 1
            elif item.status:
                counts[item.status] += 1

        findings = tuple(
            (
                claim.text,
                claim.source_page_count,
                claim.source_independence,
            )
            for claim in repeated
        )

        conflict_items = tuple(
            (
                item.first_claim,
                item.second_claim,
                item.rationale,
                item.source_independence,
            )
            for item in conflicts
        )

        plan = getattr(report, "plan", None)
        query = getattr(plan, "original", "")
        if not isinstance(query, str):
            query = ""
        evidence_findings, omitted_evidence_count = (
            self._evidence_findings(sources, query=query)
        )
        verification_counts = tuple(sorted(counts.items()))

        limitations = [
            "Extracted claims use deterministic lexical heuristics.",
            "Repeated claims do not establish independent confirmation.",
            "Source independence is unknown unless independently established.",
            "Automatically collected evidence is not assigned independent source groups; verification cannot establish independent support or contradiction.",
            "Potential contradictions are not proof of factual disagreement.",
            "Search coverage is not established as exhaustive.",
            "Evidence findings are extractive statements, not a generated or independently validated narrative conclusion.",
        ]

        if errors:
            limitations.append(
                f"Verification failed for {errors} claim(s)."
            )

        if failed:
            limitations.append(
                f"{failed} page(s) could not be processed."
            )

        if not verifications:
            limitations.append(
                "No verification results were available."
            )

        if omitted_evidence_count:
            limitations.append(
                f"{omitted_evidence_count} additional distinct evidence finding(s) were omitted from the displayed summary limit."
            )

        overview = (
            f"Processed {ingested} document(s) from "
            f"{len(sources)} attempted page(s). "
            f"Extracted {getattr(analysis, 'candidate_count', 0)} "
            f"evidence candidate(s), representing "
            f"{len(claims)} unique exact claim(s). "
            f"Prepared {len(evidence_findings)} distinct evidence-backed finding(s). "
            f"Found {len(repeated)} repeated finding(s) and "
            f"{len(conflicts)} potential conflict(s)."
        )

        if counts:
            overview += (
                " Verification outcomes: "
                + ", ".join(
                    f"{status}: {count}"
                    for status, count in verification_counts
                )
                + "."
            )

        return ResearchSynthesis(
            overview=overview,
            findings=findings,
            conflicts=conflict_items,
            verification_counts=verification_counts,
            limitations=tuple(limitations),
            evidence_findings=evidence_findings,
            omitted_evidence_count=omitted_evidence_count,
        )
