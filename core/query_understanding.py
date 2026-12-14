import re
from dataclasses import dataclass
from core.decision import decide


@dataclass(frozen=True)
class QueryPlan:
    original: str
    normalized: str
    intent: str
    topic: str
    entities: tuple
    context_topic: str
    search_target: str
    confidence: float


class QueryUnderstandingEngine:

    QUESTION_PREFIXES = (
        "what is the full form of ", "what is full form of ",
        "what's the full form of ", "what's full form of ",
        "whats the full form of ", "full form of ",
        "what do you mean by ", "what does ",
        "what is ", "what are ", "who is ", "who are ", "who was ", "who were ",
        "which is ", "which are ", "which was ", "which were ",
        "where is ", "where are ", "when is ", "when was ",
        "when did ", "why is ", "why are ", "why does ",
        "why do ", "how is ", "how are ", "how does ",
        "how do i use ", "how can i use ", "how to use ",
        "how do ", "how can ", "how to ", "define ",
        "meaning of ", "tell me about ", "describe ",
        "compare ", "difference between "
    )

    FOLLOW_UPS = {
        "explain more", "explain it", "explain this",
        "tell me more", "more details", "more detail",
        "go deeper", "elaborate", "explain in detail"
    }

    def normalize(self, text):
        return " ".join(
            re.sub(r"[.!?]+$", "", text.strip().lower()).split()
        )

    def extract_topic(self, normalized, intent, data, context_topic):
        if intent == "explain":
            return data or context_topic or ""

        if intent != "question":
            return data if isinstance(data, str) else ""

        if normalized.startswith("recall "):
            topic = data if isinstance(data, str) else normalized[7:]
        elif normalized.startswith("what do you know about "):
            topic = data if isinstance(data, str) else normalized[len("what do you know about "):]
        elif normalized.startswith("what do you remember about "):
            topic = normalized[len("what do you remember about "):]
        else:
            topic = normalized
            for prefix in self.QUESTION_PREFIXES:
                if topic.startswith(prefix):
                    topic = topic[len(prefix):]
                    break

        topic = re.sub(r"[.!?]+$", "", topic.strip())
        topic = re.sub(r"^(please|can you|could you|would you|a|an|the)\s+", "", topic)
        topic = re.sub(r"\b(please|for me)\b", "", topic).strip()

        if normalized.startswith("difference between "):
            topic = re.sub(r"\b(a|an|the)\s+", "", topic)

        topic = re.sub(r"\s+(work|works|operate|operates)$", "", topic).strip()
        topic = re.sub(r"\s+stand(?:s)?\s+for$", "", topic, flags=re.I).strip()
        return topic or normalized

    def understand(self, text, context_topic=None):
        original = text.strip()
        normalized = self.normalize(original)

        intent, data = decide(original)

        if normalized in self.FOLLOW_UPS:
            intent = "explain"
            data = None

        topic = self.extract_topic(
            normalized, intent, data, context_topic
        )
        if intent in {"question", "explain"} and context_topic and topic:
            topic_terms = set(re.findall(r"[a-z0-9]+", topic.casefold()))
            context_terms = set(re.findall(r"[a-z0-9]+", context_topic.casefold()))
            if (len(topic_terms) <= 2 and topic_terms
                    and topic_terms.issubset(context_terms)):
                topic = context_topic

        if intent in {"question", "explain"}:
            search_target = "local"
        else:
            search_target = "none"

        if not normalized:
            confidence = 0.0
        elif intent == "question" and topic:
            confidence = 0.65
        elif intent == "explain" and topic:
            confidence = 0.90
        else:
            confidence = 0.95

        entities = ()

        return QueryPlan(
            original=original,
            normalized=normalized,
            intent=intent,
            topic=topic,
            entities=entities,
            context_topic=context_topic or "",
            search_target=search_target,
            confidence=confidence,
        )
