from memory.text import tokenize

MIN_SCORE = 0.60


class OfflineRetriever:
    def __init__(self, memory, knowledge):
        self.memory = memory
        self.knowledge = knowledge

    def _score(self, query, item):
        query_words = tokenize(query)
        topic_words = tokenize(item["topic"])

        if not query_words or not topic_words:
            return 0

        overlap = len(query_words & topic_words)

        precision = overlap / len(query_words)
        recall = overlap / len(topic_words)

        if precision + recall == 0:
            return 0

        return (
            2 * precision * recall
            / (precision + recall)
        )

    def retrieve(self, query, include_stack=True):
        if not isinstance(include_stack, bool):
            raise TypeError("include_stack must be boolean")
        candidates = []

        knowledge_item = self.knowledge.find(query)
        if knowledge_item:
            candidates.append(("knowledge", knowledge_item))

        if include_stack:
            stack_item = self.memory.find_best(query)
            if stack_item:
                candidates.append(("stack", stack_item))

        if not candidates:
            return None

        best_source = None
        best_item = None
        best_score = -1

        for source, item in candidates:
            score = self._score(query, item)

            if score > best_score:
                best_source = source
                best_item = item
                best_score = score

        if best_item is None or best_score < MIN_SCORE:
            return None

        return {
            "source": best_source,
            "item": best_item,
            "score": best_score
        }
