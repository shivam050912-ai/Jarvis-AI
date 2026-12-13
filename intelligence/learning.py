import re


class LearningSession:
    FIELDS = [
        ("summary", "First, explain what this topic is. Give its definition.", True),
        ("purpose", "Why is it used? What is its purpose? (or type skip)", False),
        ("syntax", "Share its syntax or code example. Use \\n for line breaks. (or type skip)", False),
        ("example", "Explain how the example works. (or type skip)", False),
        ("when_to_use", "When should someone use it? (or type skip)", False),
        ("cautions", "What important points or mistakes should be remembered? (or type skip)", False)
    ]

    LABELS = [
        "Definition",
        "Purpose",
        "Syntax / code",
        "Example explanation",
        "When to use",
        "Important notes"
    ]

    FIELD_ALIASES = {
        "summary": 0,
        "definition": 0,
        "overview": 0,
        "purpose": 1,
        "syntax": 2,
        "code": 2,
        "example": 3,
        "example explanation": 3,
        "when_to_use": 4,
        "when to use": 4,
        "usage": 4,
        "cautions": 5,
        "notes": 5,
        "important notes": 5
    }

    QUESTION_STARTS = (
        "what ", "what is ", "what are ",
        "who ", "who is ", "who are ",
        "why ", "how ", "when ", "where ",
        "which ", "whose ", "whom ",
        "can you ", "could you ", "would you ",
        "tell me ", "explain ", "define "
    )

    COMMANDS = {
        "help", "show memory", "list memory",
        "cancel", "cancel learning",
        "exit", "quit", "stop", "goodbye", "bye",
        "save", "confirm", "review", "back"
    }

    def __init__(self):
        self.active = False
        self.topic = ""
        self.index = 0
        self.values = {}
        self.reviewing = False
        self.editing = False

    def start(self, topic):
        topic = topic.strip()

        if not topic:
            return "Please provide a topic. Example: learn CSS flexbox"

        self.active = True
        self.topic = topic
        self.index = 0
        self.values = {}
        self.reviewing = False
        self.editing = False

        return (
            f"Let's learn about: {topic}\n\n"
            f"{self.FIELDS[0][1]}\n\n"
            "Answer only this field. Type cancel to stop."
        )

    def cancel(self):
        self.active = False
        self.topic = ""
        self.index = 0
        self.values = {}
        self.reviewing = False
        self.editing = False

    def _prompt(self):
        return self.FIELDS[self.index][1]

    def _review_message(self):
        lines = [
            f"REVIEW: {self.topic}",
            "",
            "Check each field before saving."
        ]

        for i, (field, _, _) in enumerate(self.FIELDS):
            value = self.values.get(field, "")
            if not value:
                value = "(Skipped)"
            lines.extend([
                "",
                f"{self.LABELS[i]}:",
                value
            ])

        lines.extend([
            "",
            "Nothing has been saved yet.",
            "Type save to confirm.",
            "Type edit <field> to correct a field.",
            "Available fields: definition, purpose, syntax, example, when to use, cautions.",
            "Type cancel to discard this session."
        ])

        return "\n".join(lines)

    def _is_question_or_command(self, answer):
        q = answer.lower().strip().rstrip(".!?").strip()

        if q in self.COMMANDS:
            return True

        if q.startswith((
            "learn ", "teach ", "recall ",
            "explain ", "show memory"
        )):
            return True

        if q.startswith(self.QUESTION_STARTS):
            return True

        return False

    def _reject_input(self):
        field = self.LABELS[self.index]
        return (
            f"That looks like a question or command, not an answer for "
            f"'{field}'.\n"
            "Please answer the current prompt. You can also type back, "
            "skip (optional fields), or cancel."
        )

    def _finish(self, knowledge):
        topic = self.topic

        knowledge.save(
            topic=topic,
            summary=self.values.get("summary", ""),
            purpose=self.values.get("purpose", ""),
            syntax=self.values.get("syntax", ""),
            example=self.values.get("example", ""),
            when_to_use=self.values.get("when_to_use", ""),
            cautions=self.values.get("cautions", "")
        )

        self.cancel()

        return True, (
            f"Successfully learned and saved '{topic}' "
            "in permanent Knowledge Base."
        ), topic

    def accept(self, answer, knowledge):
        if not self.active:
            return False, "There is no active learning session.", None

        answer = answer.strip()
        q = answer.lower().strip().rstrip(".!?").strip()

        if self.reviewing:
            if q in {"save", "confirm", "yes"}:
                return self._finish(knowledge)

            if q in {"no", "discard"}:
                self.cancel()
                return False, "Learning session discarded. Nothing was saved.", None

            if q.startswith("edit "):
                field_name = q[5:].strip().replace("-", " ")
                field_index = self.FIELD_ALIASES.get(field_name)

                if field_index is None:
                    return (
                        False,
                        "Unknown field. Use: definition, purpose, syntax, "
                        "example, when to use, or cautions.",
                        None
                    )

                self.index = field_index
                self.reviewing = False
                self.editing = True

                return (
                    False,
                    f"Editing {self.LABELS[self.index]}.\n"
                    f"{self._prompt()}",
                    None
                )

            if q in {"back", "review"}:
                self.index = len(self.FIELDS) - 1
                self.reviewing = False
                return (
                    False,
                    f"Returning to {self.LABELS[self.index]}.\n"
                    f"{self._prompt()}",
                    None
                )

            return (
                False,
                "Please type save, edit <field>, or cancel.",
                None
            )

        if q == "back":
            if self.index == 0:
                return False, "You are already at the first field.", None

            self.index -= 1
            return (
                False,
                f"Returning to {self.LABELS[self.index]}.\n"
                f"{self._prompt()}",
                None
            )

        if q == "review":
            return False, (
                "Please finish the current field first. "
                "The review screen appears after all six fields."
            ), None

        if q in {"save", "confirm", "yes"}:
            return False, (
                "The fields are not complete yet. Finish the prompts "
                "and review your answers before saving."
            ), None

        if self._is_question_or_command(answer):
            return False, self._reject_input(), None

        field, _, required = self.FIELDS[self.index]

        if not answer and required:
            return False, (
                "This field is required. Please provide an answer."
            ), None

        if q == "skip":
            if required:
                return False, (
                    "This field is required. The definition cannot be skipped."
                ), None
            self.values[field] = ""
        else:
            self.values[field] = answer.replace("\\n", "\n")

        self.index += 1

        if self.editing:
            self.editing = False
            self.reviewing = True
            return False, self._review_message(), None

        if self.index < len(self.FIELDS):
            return (
                False,
                self._prompt() + "\n\n"
                "Answer this field, type back to revisit the previous field, "
                "or type cancel to stop.",
                None
            )

        self.reviewing = True
        return False, self._review_message(), None
