from dataclasses import dataclass


@dataclass(frozen=True)
class LogicalInference:
    conclusion: str
    rule: str
    premise_ids: tuple


class LogicalInferenceEngine:
    MAX_INFERENCES = 100

    def infer(self, evidence):
        evidence = tuple(evidence)
        rules = []
        known = {}

        for index, item in enumerate(evidence):
            if item.evidence_type not in {"fact", "inference"}:
                continue

            text = item.text.strip().lower()
            evidence_id = item.source_id or str(index)

            if text.startswith("if ") and " then " in text:
                condition, conclusion = text[3:].split(" then ", 1)
                condition = condition.strip().rstrip(".!? ")
                conclusion = conclusion.strip().rstrip(".!? ")
                if condition and conclusion:
                    rules.append((condition, conclusion, evidence_id))
            else:
                fact = text.rstrip(".!? ")
                known.setdefault(fact, (evidence_id,))

        results = []
        changed = True

        while changed and len(results) < self.MAX_INFERENCES:
            changed = False

            for condition, conclusion, rule_id in rules:
                if condition not in known or conclusion in known:
                    continue

                premise_ids = tuple(dict.fromkeys(
                    (rule_id,) + known[condition]
                ))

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
