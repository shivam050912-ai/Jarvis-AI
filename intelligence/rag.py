import re

from memory.text import tokenize
from intelligence.answer_modes import build_extractive_answer
from intelligence.research_intelligence import ResearchQueryIntelligence

MIN_RAG_SCORE = 0.60
QUERY_FRAME_WORDS = {
    "what", "do", "you", "know", "about", "tell", "me",
    "explain", "describe", "give", "show", "please",
    "the", "a", "an", "is", "are", "was", "were",
    "who", "where", "when", "why", "how", "can",
    "could", "would", "should", "does", "did",
    "of", "for", "to", "in", "on", "with",
}

CONVERSATIONAL_WORDS = {
    "hello", "hi", "hey", "jarvis", "good", "morning",
    "afternoon", "evening", "bye", "goodbye", "thanks",
    "thank", "please", "up", "uo", "whats",
}


class RAGEngine:
    def __init__(self, memory, knowledge, document_store):
        self.memory = memory
        self.knowledge = knowledge
        self.document_store = document_store

    def _score_fields(self, query_words, *fields):
        if not query_words:
            return 0.0
        normalized_query_words = set()
        for word in query_words:
            normalized_query_words.update(ResearchQueryIntelligence.normalize_terms(str(word)))
        if not normalized_query_words:
            return 0.0

        target_words = set()
        for field in fields:
            if field is None:
                continue
            if isinstance(field, (tuple, list, set)):
                field = " ".join(str(value) for value in field)
            target_words.update(ResearchQueryIntelligence.normalize_terms(str(field)))

        if not target_words:
            return 0.0
        matched = sum(
            any(ResearchQueryIntelligence.terms_match(term, candidate)
                for candidate in target_words)
            for term in normalized_query_words
        )
        return matched / len(normalized_query_words)

    @staticmethod
    def _normalize_query_words(query):
        return set(ResearchQueryIntelligence.normalize_terms(query))

    @staticmethod
    def _normalize_search_query(query):
        # Keep user wording intact; token normalization belongs to the index.
        return " ".join(str(query).split())

    @staticmethod
    def _is_navigation_chunk(text):
        lines = [line.strip() for line in str(text).splitlines() if line.strip()]
        bullets = [line[1:].strip() for line in lines if line.startswith(("-", "•", "*"))]
        if len(bullets) < 6:
            return False
        short_bullets = sum(len(line.split()) <= 8 for line in bullets)
        sentence_lines = sum(bool(re.search(r"[.!?]", line)) for line in lines)
        return short_bullets / len(bullets) >= 0.70 and sentence_lines <= 2

    def extract_answer(self, query, answer_mode="normal", limit=5):
        results = self.retrieve(query, limit=limit)
        passages = []
        passage_titles = []
        for result in results:
            if result["source"] != "document":
                continue
            item = result["item"]
            text = item.get("text", "")
            if self._is_navigation_chunk(text):
                continue
            passages.append(text)
            heading_path = item.get("heading_path", ())
            if isinstance(heading_path, str):
                heading_path = (heading_path,) if heading_path else ()
            section_scope = (
                item.get("section_title")
                or " ".join(str(part) for part in heading_path)
            )
            passage_titles.append(
                f"{item.get('title', '')} || {section_scope}"
            )
        if not passages:
            return None
        formatted = build_extractive_answer(
            passages, query, answer_mode, source_titles=passage_titles
        )
        if not formatted.text or formatted.word_count == 0:
            return None
        return formatted.text

    def retrieve(self, query, limit=5, include_stack=True):
        if not isinstance(query, str):
            raise TypeError("Query must be a string")
        if not isinstance(include_stack, bool):
            raise TypeError("include_stack must be boolean")

        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or limit < 1
        ):
            raise ValueError("Limit must be a positive integer")

        query_words = self._normalize_query_words(query)
        if (not query_words or ResearchQueryIntelligence.is_greeting(query)):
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

        if include_stack:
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

        search_query = self._normalize_search_query(query)
        chunks = self.document_store.find_chunks(
            search_query, limit=limit
        )

        for chunk in chunks:
            chunk_text = chunk.get("text", "")
            if self._is_navigation_chunk(chunk_text):
                continue
            content_score = self._score_fields(query_words, chunk_text)
            metadata_score = self._score_fields(
                query_words,
                chunk.get("title"),
                chunk.get("section_title"),
                chunk.get("heading_path"),
            )
            score = content_score * 0.80 + metadata_score * 0.20
            if metadata_score >= 0.80:
                score = max(score, MIN_RAG_SCORE)
            if (content_score > 0 or metadata_score >= 0.80) and score > 0:
                candidates.append({
                    "source": "document",
                    "item": chunk,
                    "score": score,
                    "content_score": content_score,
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

    def build_context(self, query, limit=5, include_stack=True):
        results = self.retrieve(
            query, limit=limit, include_stack=include_stack
        )

        sources = []
        context_parts = []
        passages = []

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
                passages.append({
                    "text": text,
                    "title": item.get("topic", ""),
                    "source": source,
                })

            elif source == "stack":
                text = item["topic"] + "\n" + item["content"]
                metadata = {"topic": item["topic"]}
                passages.append({
                    "text": text,
                    "title": item.get("topic", ""),
                    "source": source,
                })

            else:
                text = item["text"]
                passages.append({
                    "text": text,
                    "title": item.get("title", ""),
                    "section_title": item.get("section_title", ""),
                    "heading_path": item.get("heading_path", ()),
                    "source_url": item.get("source_url", ""),
                    "canonical_url": item.get("canonical_url", ""),
                    "source": source,
                })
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
            "passages": passages,
            "result_count": len(results),
        }
