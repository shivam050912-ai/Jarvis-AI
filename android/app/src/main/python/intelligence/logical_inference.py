from dataclasses import dataclass
import re


@dataclass(frozen=True)
class LogicalInference:
    conclusion: str
    rule: str
    premise_ids: tuple


def split_statements(text):
    """Split simple text records into independent sentence/line statements."""
    if not isinstance(text, str):
        return ()
    pieces = re.split(r"(?<=[.!?])\s+|\n+", text)
    return tuple(part.strip().rstrip(".!? ") for part in pieces if part.strip().rstrip(".!? "))


class LogicalInferenceEngine:
    MAX_INFERENCES = 100

    def infer(self, evidence):
        evidence = tuple(evidence)
        rules = []
        known = {}

        for index, item in enumerate(evidence):
            if item.evidence_type not in {"fact", "inference"}:
                continue
            evidence_id = item.source_id or str(index)
            for statement in split_statements(item.text):
                text = statement.lower().strip()
                if text.startswith("if ") and " then " in text:
                    condition, conclusion = text[3:].split(" then ", 1)
                    condition = condition.strip().rstrip(".!? ")
                    conclusion = conclusion.strip().rstrip(".!? ")
                    if condition and conclusion:
                        rules.append((condition, conclusion, evidence_id))
                else:
                    fact = text.rstrip(".!? ")
                    if fact:
                        known.setdefault(fact, (evidence_id,))

        results = []
        changed = True
        while changed and len(results) < self.MAX_INFERENCES:
            changed = False
            for condition, conclusion, rule_id in rules:
                if condition not in known or conclusion in known:
                    continue
                premise_ids = tuple(dict.fromkeys((rule_id,) + known[condition]))
                inference = LogicalInference(
                    conclusion=conclusion,
                    rule="modus_ponens",
                    premise_ids=premise_ids,
                )
                results.append(inference)
                known[conclusion] = inference.premise_ids
                changed = True
                if len(results) >= self.MAX_INFERENCES:
                    break
        return tuple(results)
