from intelligence.reasoning_models import ReasoningEvidence


class ReasoningContextBuilder:
    SOURCE_FIELDS = {
        "knowledge": (
            "topic", "summary", "purpose", "syntax",
            "example", "when_to_use", "cautions",
        ),
        "stack": ("topic", "content"),
        "document": ("text",),
    }

    def build(self, results, promote_local=False):
        evidence = []

        for result in results:
            if not isinstance(result, dict):
                continue

            source_type = result.get("source")
            item = result.get("item")
            score = result.get("score")

            if source_type not in self.SOURCE_FIELDS:
                continue
            if not isinstance(item, dict):
                continue
            if score is None:
                continue

            fields = self.SOURCE_FIELDS[source_type]
            text = "\n".join(
                str(item[field]).strip()
                for field in fields
                if item.get(field) and str(item[field]).strip()
            )

            if not text:
                continue

            if source_type == "document":
                source = item.get("source_url", "")
                source_id = (
                    f"document:{item.get('document_id', '')}:"
                    f"chunk:{item.get('chunk_index', '')}"
                )
            else:
                source = f"rag:{source_type}"
                source_id = (
                    f"{source_type}:"
                    f"{item.get('id', item.get('topic', 'unknown'))}"
                )

            evidence_type = (
                "fact" if promote_local and source_type in {"knowledge", "stack"}
                else "retrieved"
            )

            try:
                item_evidence = ReasoningEvidence(
                    text=text,
                    evidence_type=evidence_type,
                    source=source,
                    source_id=source_id,
                    relevance_score=score,
                )
            except (TypeError, ValueError):
                continue
            evidence.append(item_evidence)

        return tuple(evidence)
