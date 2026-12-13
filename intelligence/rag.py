from memory.text import tokenize

MIN_RAG_SCORE = 0.60


class RAGEngine:
    def __init__(self, memory, knowledge, document_store):
        self.memory = memory
        self.knowledge = knowledge
        self.document_store = document_store

    def _score_fields(self, query_words, *fields):
        if not query_words:
            return 0.0

        target_words = set()

        for field in fields:
            if field is None:
                continue
            if isinstance(field, (tuple, list, set)):
                field = " ".join(str(value) for value in field)
            target_words.update(tokenize(str(field)))

        if not target_words:
            return 0.0

        return len(query_words & target_words) / len(query_words)

    def retrieve(self, query, limit=5):
        if not isinstance(query, str):
            raise TypeError("Query must be a string")

        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or limit < 1
        ):
            raise ValueError("Limit must be a positive integer")

        query_words = tokenize(query)
        if not query_words:
            return []

        candidates = []

        knowledge_item = self.knowledge.find(query)
        if knowledge_item:
            score = self._score_fields(
                query_words,
                knowledge_item.get("topic"),
                knowledge_item.get("summary"),
                knowledge_item.get("purpose"),
                knowledge_item.get("syntax"),
                knowledge_item.get("example"),
                knowledge_item.get("when_to_use"),
                knowledge_item.get("cautions"),
            )
            if score > 0:
                candidates.append({
                    "source": "knowledge",
                    "item": knowledge_item,
                    "score": score,
                })

        stack_item = self.memory.find_best(query)
        if stack_item:
            score = self._score_fields(
                query_words,
                stack_item.get("topic"),
                stack_item.get("content"),
            )
            if score > 0:
                candidates.append({
                    "source": "stack",
                    "item": stack_item,
                    "score": score,
                })

        chunks = self.document_store.find_chunks(
            query, limit=limit
        )

        for chunk in chunks:
            score = self._score_fields(
                query_words,
                chunk.get("text"),
                chunk.get("title"),
                chunk.get("section_title"),
                chunk.get("heading_path"),
            )
            if score > 0:
                candidates.append({
                    "source": "document",
                    "item": chunk,
                    "score": score,
                })

        priority = {
            "knowledge": 0,
            "stack": 1,
            "document": 2,
        }

        candidates.sort(
            key=lambda result: (
                -result["score"],
                priority[result["source"]],
                result["item"].get("id", 0),
            )
        )

        return [
            item for item in candidates
            if item['score'] >= MIN_RAG_SCORE
        ][:limit]

    def build_context(self, query, limit=5):
        results = self.retrieve(query, limit=limit)

        sources = []
        context_parts = []

        for index, result in enumerate(results, start=1):
            source = result["source"]
            item = result["item"]

            if source == "knowledge":
                text = "\n".join(
                    value for value in (
                        item["topic"],
                        item["summary"],
                        item.get("purpose", ""),
                        item.get("syntax", ""),
                        item.get("example", ""),
                        item.get("when_to_use", ""),
                        item.get("cautions", ""),
                    )
                    if value
                )
                metadata = {"topic": item["topic"]}

            elif source == "stack":
                text = item["topic"] + "\n" + item["content"]
                metadata = {"topic": item["topic"]}

            else:
                text = item["text"]
                metadata = {
                    "document_id": item["document_id"],
                    "title": item["title"],
                    "section_title": item["section_title"],
                    "heading_path": item["heading_path"],
                    "source_url": item["source_url"],
                    "canonical_url": item["canonical_url"],
                    "chunk_index": item["chunk_index"],
                }

            sources.append({
                "reference": index,
                "source": source,
                "score": result["score"],
                **metadata,
            })

            context_parts.append(
                f"[Source {index}: {source}]\n{text}"
            )

        return {
            "query": query,
            "context": "\n\n".join(context_parts),
            "sources": sources,
            "result_count": len(results),
        }
