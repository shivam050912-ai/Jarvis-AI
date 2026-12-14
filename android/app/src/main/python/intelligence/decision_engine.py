from dataclasses import dataclass, field
from types import MappingProxyType
import math


@dataclass(frozen=True)
class DecisionCriterion:
    name: str
    weight: float = 1.0
    maximize: bool = True

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Criterion name is required.")
        if (
            isinstance(self.weight, bool)
            or not isinstance(self.weight, (int, float))
            or not math.isfinite(self.weight)
            or self.weight <= 0
        ):
            raise ValueError("Criterion weight must be positive and finite.")
        if not isinstance(self.maximize, bool):
            raise ValueError("maximize must be boolean.")


@dataclass(frozen=True)
class DecisionAlternative:
    name: str
    scores: dict = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Alternative name is required.")
        if not isinstance(self.scores, dict):
            raise TypeError("Scores must be a dictionary.")
        for name, score in self.scores.items():
            if (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not math.isfinite(score)
            ):
                raise ValueError(f"Invalid score for {name}.")
        object.__setattr__(
            self, "scores", MappingProxyType(dict(self.scores))
        )


@dataclass(frozen=True)
class DecisionResult:
    winner: str
    tied: tuple = field(default_factory=tuple)
    scores: tuple = field(default_factory=tuple)
    rationale: str = ""
    uncertainty: str = "unknown"


class DecisionEngine:
    def compare(self, alternatives, criteria):
        alternatives = tuple(alternatives)
        criteria = tuple(criteria)

        if len(alternatives) < 2:
            raise ValueError("At least two alternatives are required.")
        if not criteria:
            raise ValueError("At least one criterion is required.")
        if not all(isinstance(a, DecisionAlternative) for a in alternatives):
            raise TypeError("Invalid alternative.")
        if not all(isinstance(c, DecisionCriterion) for c in criteria):
            raise TypeError("Invalid criterion.")

        names = [a.name for a in alternatives]
        if len(set(names)) != len(names):
            raise ValueError("Alternative names must be unique.")

        criterion_names = [c.name for c in criteria]
        if len(set(criterion_names)) != len(criterion_names):
            raise ValueError("Criterion names must be unique.")

        for alternative in alternatives:
            missing = set(criterion_names) - set(alternative.scores)
            extra = set(alternative.scores) - set(criterion_names)
            if missing or extra:
                raise ValueError(
                    f"{alternative.name}: missing scores "
                    f"{sorted(missing)}; unknown scores {sorted(extra)}."
                )
            for criterion in criteria:
                score = alternative.scores[criterion.name]
                if not 0 <= score <= 10:
                    raise ValueError("Scores must be between 0 and 10.")

        total_weight = sum(c.weight for c in criteria)
        results = []

        for alternative in alternatives:
            breakdown = []
            total = 0.0

            for criterion in criteria:
                raw = alternative.scores[criterion.name]
                adjusted = raw if criterion.maximize else 10 - raw
                contribution = adjusted * criterion.weight
                total += contribution
                breakdown.append(
                    (criterion.name, raw, contribution / total_weight)
                )

            results.append({
                "name": alternative.name,
                "score": total / total_weight,
                "breakdown": tuple(breakdown),
            })

        results.sort(key=lambda item: (-item["score"], item["name"]))
        best_score = results[0]["score"]
        tied = tuple(
            item["name"] for item in results
            if math.isclose(item["score"], best_score, rel_tol=1e-9, abs_tol=1e-9)
        )

        winner = tied[0] if len(tied) == 1 else ""
        rationale = (
            f"Compared {len(alternatives)} alternatives using "
            f"{len(criteria)} weighted criteria. "
            + (
                f"{winner} has the highest weighted score."
                if winner else
                f"{', '.join(tied)} are tied."
            )
            + " Scores represent the supplied preferences, not probabilities."
        )

        return DecisionResult(
            winner=winner,
            tied=tied if len(tied) > 1 else (),
            scores=tuple(
                (item["name"], item["score"], item["breakdown"])
                for item in results
            ),
            rationale=rationale,
            uncertainty="preference_dependent",
        )
