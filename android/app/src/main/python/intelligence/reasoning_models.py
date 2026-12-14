from dataclasses import dataclass, field
import math


VALID_EVIDENCE_TYPES = {
    "fact", "assumption", "unknown", "inference", "retrieved"
}


@dataclass(frozen=True)
class ReasoningProblem:
    question: str
    objective: str = ""
    constraints: tuple = field(default_factory=tuple)


@dataclass(frozen=True)
class ReasoningEvidence:
    text: str
    evidence_type: str = "fact"
    source: str = ""
    source_id: str = ""
    relevance_score: float = None

    def __post_init__(self):
        if not self.text.strip():
            raise ValueError("Evidence text is required.")
        if self.evidence_type not in VALID_EVIDENCE_TYPES:
            raise ValueError("Invalid evidence type.")
        if self.relevance_score is not None:
            if (
                isinstance(self.relevance_score, bool)
                or not isinstance(self.relevance_score, (int, float))
                or not math.isfinite(self.relevance_score)
                or not 0 <= self.relevance_score <= 1
            ):
                raise ValueError("Invalid relevance score.")


@dataclass(frozen=True)
class ReasoningStep:
    operation: str
    explanation: str
    evidence_ids: tuple = field(default_factory=tuple)


@dataclass(frozen=True)
class ReasoningConclusion:
    text: str
    rationale: str
    uncertainty: str = "unknown"
    assumptions: tuple = field(default_factory=tuple)
    unknowns: tuple = field(default_factory=tuple)
    steps: tuple = field(default_factory=tuple)
    relevant_evidence: tuple = field(default_factory=tuple)
    unrelated_evidence: tuple = field(default_factory=tuple)
    conflicts: tuple = field(default_factory=tuple)
