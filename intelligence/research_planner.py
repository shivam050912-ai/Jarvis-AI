import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ResearchPlan:
    original: str
    questions: tuple
    strategy: str
    research_dimensions: tuple = ()
    coverage_goals: tuple = ()


class ResearchPlanner:
    def __init__(self, max_questions=5):
        if (
            not isinstance(max_questions, int)
            or isinstance(max_questions, bool)
            or max_questions < 1
        ):
            raise ValueError("max_questions must be a positive integer")

        self.max_questions = max_questions

    def _unique(self, questions):
        result = []
        seen = set()

        for question in questions:
            question = " ".join(question.split()).strip()

            if not question:
                continue

            key = question.casefold().rstrip(" .?!")

            if key not in seen:
                seen.add(key)
                result.append(question)

            if len(result) >= self.max_questions:
                break

        return tuple(result)

    def _broad_research(self, query):
        patterns = (
            r"^(?:please\s+)?(?:(?:do\s+(?:a\s+)?(?:deep\s+)?research|(?:deep\s+)?research)\s+(?:(?:on|into|about)\s+|(?!and\b|or\b))|deep dive into\s+|investigate\s+)(.+?)\s*[?.!]*$",
        )

        for pattern in patterns:
            match = re.search(pattern, query, re.IGNORECASE)

            if match:
                return match.group(1).strip(" .?!")

        return ""

    def plan(self, query):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Research query cannot be empty")

        original = query.strip()
        normalized = " ".join(original.split())

        comparison = re.search(
            r"^(?:compare|difference between)\s+(.+?)\s+(?:and|with|versus|vs\.?)\s+(.+?)\s*[?.!]*$",
            normalized,
            re.IGNORECASE,
        )

        if comparison:
            first, second = (
                part.strip(" .?!")
                for part in comparison.groups()
            )
            questions = [
                normalized,
                f"What is {first}?",
                f"What is {second}?",
                f"What is the difference between {first} and {second}?",
            ]
            strategy = "comparison"
            dimensions = (
                "core concepts",
                "similarities and differences",
                "strengths and limitations",
            )
            goals = (
                "Understand both subjects",
                "Identify meaningful similarities and differences",
                "Compare their strengths and limitations",
            )

        else:
            tradeoffs = re.search(
                r"^(?:what are the )?(?:pros and cons|advantages and disadvantages|benefits and drawbacks) of\s+(.+?)\s*[?.!]*$",
                normalized,
                re.IGNORECASE,
            )

            if tradeoffs:
                subject = tradeoffs.group(1).strip(" .?!")
                questions = [
                    normalized,
                    f"What are the benefits of {subject}?",
                    f"What are the limitations of {subject}?",
                ]
                strategy = "tradeoffs"
                dimensions = (
                    "benefits",
                    "limitations and risks",
                    "practical implications",
                )
                goals = (
                    "Identify potential benefits",
                    "Identify limitations and risks",
                    "Understand practical implications",
                )

            else:
                subject = self._broad_research(normalized)

                if subject:
                    questions = [
                        normalized,
                        f"What is the background and context of {subject}?",
                        f"How does {subject} work?",
                        f"What are the main applications of {subject}?",
                        f"What are the benefits and limitations of {subject}?",
                    ]
                    strategy = "broad_research"
                    dimensions = (
                        "background and context",
                        "working principles",
                        "applications",
                        "benefits and limitations",
                        "supporting evidence and developments",
                    )
                    goals = (
                        "Establish background and context",
                        "Understand how the subject works",
                        "Identify practical applications",
                        "Evaluate benefits and limitations",
                        "Identify relevant supporting evidence",
                    )
                else:
                    questions = [normalized]
                    strategy = "single_question"
                    dimensions = ("core concepts",)
                    goals = ("Answer the original question",)

        return ResearchPlan(
            original=original,
            questions=self._unique(questions),
            strategy=strategy,
            research_dimensions=dimensions,
            coverage_goals=goals,
        )
