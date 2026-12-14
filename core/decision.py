import re

def decide(text):
    raw = text.strip()
    q = re.sub(r"[.!?]+$", "", raw.lower()).strip()

    if q in {"exit", "quit", "stop", "goodbye", "bye"}:
        return "exit", None

    if q in {"ok", "okay", "alright", "all right", "got it", "understood", "cool"}:
        return "acknowledgement", None

    if q in {
        "full form of ok", "what is the full form of ok", "what's the full form of ok",
    }:
        return "ok_meaning", None

    if q in {
        "thank you", "thanks", "thankyou", "thx", "thanks jarvis",
        "thank you jarvis", "thank jarvis", "thanks a lot", "thank you so much",
        "many thanks", "much appreciated", "appreciate it",
    }:
        return "gratitude", None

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

    if q in {
        "who created you", "who made you",
        "who is your creator", "who is your developer",
        "who is shivam kumar", "who's shivam kumar",
        "tell me about shivam kumar",
    }:
        return "creator", None

    if q in {
        "who are you", "what are you", "what is your name",
        "what can you do", "introduce yourself"
    }:
        return "identity", None

    # A bare wake word or direct presence check is conversation, not a topic.
    if q in {
        "jarvis", "are you there jarvis", "jarvis are you there",
        "you there jarvis", "jarvis you there",
    }:
        return "casual", None

    # Conversational inputs must be routed before the knowledge pipeline.
    # Strip a direct JARVIS vocative and collapse repeated greetings.
    greeting_q = re.sub(r"\bjarvis\b", "", q).strip()
    greeting_q = re.sub(r"\s+", " ", greeting_q)
    if greeting_q in {
        "hi", "hello", "hey", "hi hi", "hello hello", "hey hey",
        "good morning", "good afternoon", "good evening",
        "good night", "good midnight", "hello good morning",
        "hello good afternoon", "hello good evening", "hello good night",
        "hi good morning", "hi good afternoon", "hi good evening",
        "hey good morning", "hey good afternoon", "hey good evening",
    }:
        greeting = next((item for item in ("good morning", "good afternoon", "good evening", "good night", "good midnight") if greeting_q.endswith(item)), greeting_q)
        return "greeting", greeting

    # Common greeting typos should remain conversation, not knowledge queries.
    greeting_typos = {
        "good moring": "good morning",
        "good mornig": "good morning",
        "good evenig": "good evening",
        "good nite": "good night",
        "good nigth": "good night",
    }
    if greeting_q in greeting_typos:
        return "greeting", greeting_typos[greeting_q]

    praise_q = greeting_q.strip(" ,.!?")
    if praise_q in {
        "great work", "excellent", "good job", "nice work", "well done",
        "awesome", "fantastic", "you worked well", "you did great",
        "you did a great job", "perfect", "brilliant work", "great job",
    }:
        return "positive_feedback", None

    casual_q = greeting_q.replace("what's uo", "what's up").replace("whats uo", "what's up")
    casual_q = re.sub(r"\s+", " ", casual_q).strip(" ,.!?")
    if casual_q in {
        "what's up", "whats up", "how are you", "how are you doing",
        "how's it going", "hows it going", "how are things",
        "hello what's up", "hello whats up", "hi what's up", "hey what's up",
        "hello how are you", "hi how are you", "hey how are you",
    }:
        return "casual", None

    if q in {"time", "what time is it", "tell me the time"}:
        return "time", None

    return "question", raw
