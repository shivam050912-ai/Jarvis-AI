from datetime import datetime
from config.settings import NAME, CREATOR, VERSION

class Conversation:
    def respond(self, intent, data, memory):

        if intent == "exit":
            return "Goodbye. JARVIS is shutting down."

        if intent == "help":
            return (
                "Available commands:\n"
                "teach <topic> = <information>\nlearn <topic>\n"
                "recall <topic>\n"
                "what do you know about <topic>\n"
                "show memory\n"
                "what time is it\n"
                "Answer length: append :short (50-60 words), :deep (70-80), or :long (110-120).\n"
                "Direct web search: append :online (bypasses local databases).\n"
                "You can combine search modes, for example: <topic> :online :deep\n"
                "Web search: search <topic or question>, then open <number>\n"
                "Local search: search local <topic or question>\n"
                "Deep research: research <topic or question>\n"
                "Local index: index status | refresh index\n"
                "Music: play <song>, play music, search song <name>, pause music, resume music, next song, previous song, stop music.\n"
                "Local music (Termux): play local music | play local <song>.\n"
                "If sources do not contain enough detail, I will say so instead of padding an answer.\n"
                "exit"
            )

        if intent == "teach_help":
            return "Use this format: teach topic = information to remember."

        if intent == "teach":
            topic, content = data
            memory.teach(topic, content)
            return f"Saved in Stack Memory: {topic}"

        if intent == "list_memory":
            topics = memory.list_topics()

            if not topics:
                return "My Stack Memory is currently empty."

            return "Stored topics:\n" + "\n".join(
                f"- {topic}" for topic in topics
            )

        if intent == "creator":
            return f"{CREATOR} is my creator."

        if intent == "gratitude":
            return "You're welcome! I'm glad I could help."

        if intent == "acknowledgement":
            return "Got it. Let me know what you would like to do next."

        if intent == "positive_feedback":
            return "Thank you! I'm glad I could help."

        if intent == "ok_meaning":
            return (
                "OK does not have one universally accepted official full form. "
                "It is commonly linked to the humorous spelling 'oll korrect', "
                "meaning 'all correct'."
            )

        if intent == "identity":
            return (
                f"I am {NAME}, version {VERSION}. "
                "I am a locally running personal assistant. "
                "I currently use Python algorithms and my own local Stack Memory. "
                "I do not use third-party AI APIs."
            )

        if intent == "greeting":
            if data in {"good morning", "good afternoon", "good evening", "good night", "good midnight"}:
                greeting = data.title()
            else:
                greeting = "Hello"
            return f"{greeting}! JARVIS is online. What shall we work on?"

        if intent == "casual":
            return "I'm here and ready to help. What's on your mind?"

        if intent == "time":
            return datetime.now().astimezone().strftime(
                "The current local time is %I:%M %p, %d %B %Y."
            )

        if intent == "question":
            result = memory.find_best(data)

            if result:
                return (
                    f"From my Stack Memory — {result['topic']}:\n"
                    f"{result['content']}"
                )

            return (
                "I don't have reliable information about that in my "
                "current knowledge base.\n"
                "You can teach me using:\n"
                "teach <topic> = <information>"
            )

        return "I could not identify that request."
