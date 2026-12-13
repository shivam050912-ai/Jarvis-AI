import re

def decide(text):
    raw = text.strip()
    q = re.sub(r"[.!?]+$", "", raw.lower()).strip()

    if q in {"exit", "quit", "stop", "goodbye", "bye"}:
        return "exit", None

    if q in {"cancel", "cancel learning"}:
        return "cancel", None

    if q in {"help", "commands"}:
        return "help", None

    if q == "learn":
        return "learn_help", None

    if q.startswith(("learn ", "learn:")):
        rest = raw[6:].strip() if q.startswith("learn ") else raw[6:].strip()

        if "=" in rest:
            topic, content = rest.split("=", 1)
            if topic.strip() and content.strip():
                return "teach", (topic.strip(), content.strip())
            return "teach_help", None

        if rest:
            return "learn_topic", rest

        return "learn_help", None

    if q.startswith(("teach ", "teach:")):
        rest = raw[6:].strip()

        if "=" not in rest:
            return "teach_help", None

        topic, content = rest.split("=", 1)

        if not topic.strip() or not content.strip():
            return "teach_help", None

        return "teach", (topic.strip(), content.strip())

    if q in {"memory", "show memory", "list memory"}:
        return "list_memory", None

    if q in {
        "explain", "explain in detail", "explain more",
        "explain it", "explain this", "tell me more",
        "more details", "more detail", "elaborate", "go deeper"
    }:
        return "explain", None

    if q.startswith("explain "):
        return "explain", raw[8:].strip()

    if q.startswith("recall "):
        return "question", raw[7:].strip()

    if q.startswith("what do you know about "):
        return "question", raw[len("what do you know about "):].strip()

    if any(x in q for x in (
        "who created you", "who made you",
        "who is your creator", "who is your developer"
    )):
        return "creator", None

    if q in {
        "who are you", "what are you", "what is your name",
        "what can you do", "introduce yourself"
    }:
        return "identity", None

    if q in {"hi", "hello", "hey", "good morning", "good evening"}:
        return "greeting", None

    if q in {"time", "what time is it", "tell me the time"}:
        return "time", None

    return "question", raw
