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
                "exit"
            )

        if intent == "teach_help":
            return "Use this format: teach HTML div tag = A div is a block-level container element."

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
            return f"My creator is {CREATOR}."

        if intent == "identity":
            return (
                f"I am {NAME}, version {VERSION}. "
                "I am a locally running personal assistant. "
                "I currently use Python algorithms and my own local Stack Memory. "
                "I do not use third-party AI APIs."
            )

        if intent == "greeting":
            return "Hello! JARVIS is online. What shall we work on?"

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
