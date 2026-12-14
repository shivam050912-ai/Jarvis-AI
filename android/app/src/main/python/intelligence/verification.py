from dataclasses import dataclass


SUPPORTED = "SUPPORTED"
DISPUTED = "DISPUTED"
UNSUPPORTED = "UNSUPPORTED"
INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"

SUPPORTS = "supports"
CONTRADICTS = "contradicts"
MENTIONS = "mentions"
UNCLEAR = "unclear"

VALID_STANCES = {
    SUPPORTS, CONTRADICTS, MENTIONS, UNCLEAR
}


@dataclass(frozen=True)
class VerificationResult:
    status: str
    rationale: str
    evidence_count: int
    supporting_groups: tuple
    contradicting_groups: tuple


class VerificationEngine:
    def verify(self, evidence, search_complete=False):
        if not isinstance(search_complete, bool):
            raise TypeError("search_complete must be a boolean")

        try:
            evidence = tuple(evidence)
        except TypeError as exc:
            raise TypeError("Evidence must be iterable") from exc

        support = set()
        contradiction = set()

        for item in evidence:
            if not isinstance(item, dict):
                raise TypeError("Evidence item must be a dictionary")

            stance = item.get("stance", UNCLEAR)
            group = item.get("source_group")

            if not isinstance(stance, str) or stance not in VALID_STANCES:
                raise ValueError("Invalid evidence stance")

            if group is not None:
                if not isinstance(group, str) or not group.strip():
                    raise ValueError("Invalid source group")
                group = group.strip()

            if group is None:
                continue

            if stance == SUPPORTS:
                support.add(group)
            elif stance == CONTRADICTS:
                contradiction.add(group)

        independent_support = support - contradiction
        independent_contradiction = contradiction - support

        if independent_support and independent_contradiction:
            status = DISPUTED
            rationale = (
                "Independent source groups provide conflicting evidence."
            )
        elif len(independent_support) >= 2:
            status = SUPPORTED
            rationale = (
                "At least two explicitly independent source groups "
                "support the claim."
            )
        elif search_complete and not support:
            status = UNSUPPORTED
            if contradiction:
                rationale = (
                    "The declared search coverage found no supporting "
                    "evidence and identified contradictory evidence."
                )
            else:
                rationale = (
                    "The declared search coverage found no supporting evidence."
                )
        else:
            status = INSUFFICIENT_EVIDENCE
            rationale = (
                "Available evidence does not establish sufficient "
                "independent support or contradiction."
            )

        return VerificationResult(
            status=status,
            rationale=rationale,
            evidence_count=len(evidence),
            supporting_groups=tuple(sorted(support)),
            contradicting_groups=tuple(sorted(contradiction)),
        )
