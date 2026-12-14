import unittest
from dataclasses import FrozenInstanceError

from core.query_understanding import (
    QueryPlan,
    QueryUnderstandingEngine,
)


class QueryUnderstandingTests(unittest.TestCase):

    def setUp(self):
        self.engine = QueryUnderstandingEngine()

    def test_normalization(self):
        result = self.engine.understand("  WHAT IS Python?  ")
        self.assertEqual(result.normalized, "what is python")

    def test_original_text_is_preserved(self):
        text = "What is Python?"
        result = self.engine.understand(text)
        self.assertEqual(result.original, text)

    def test_what_is_topic(self):
        result = self.engine.understand(
            "What is a Python function?"
        )
        self.assertEqual(result.topic, "python function")

    def test_who_was_person_question_extracts_the_person_name(self):
        result = self.engine.understand("Who was Albert Einstein?")
        self.assertEqual(result.topic, "albert einstein")
        self.assertEqual(result.intent, "question")

    def test_html_topic(self):
        result = self.engine.understand(
            "What is an HTML div tag?"
        )
        self.assertEqual(result.topic, "html div tag")

    def test_how_does_work_cleanup(self):
        result = self.engine.understand(
            "How does CSS flexbox work?"
        )
        self.assertEqual(result.topic, "css flexbox")

    def test_function_word_is_preserved(self):
        result = self.engine.understand(
            "How does Python function?"
        )
        self.assertEqual(result.topic, "python function")

    def test_javascript_functions_are_preserved(self):
        result = self.engine.understand(
            "How do JavaScript functions work?"
        )
        self.assertEqual(result.topic, "javascript functions")

    def test_how_do_i_use(self):
        result = self.engine.understand(
            "How do I use Python decorators?"
        )
        self.assertEqual(result.topic, "python decorators")

    def test_how_to_use(self):
        result = self.engine.understand(
            "How to use React hooks?"
        )
        self.assertEqual(result.topic, "react hooks")

    def test_tell_me_about(self):
        result = self.engine.understand(
            "Tell me about Python decorators"
        )
        self.assertEqual(result.topic, "python decorators")

    def test_difference_between(self):
        result = self.engine.understand(
            "Difference between a list and a tuple"
        )
        self.assertEqual(result.topic, "list and tuple")

    def test_explicit_explain(self):
        result = self.engine.understand(
            "Explain HTML div tag"
        )
        self.assertEqual(result.intent, "explain")
        self.assertEqual(result.topic, "HTML div tag")

    def test_follow_up_uses_context(self):
        result = self.engine.understand(
            "Explain more",
            context_topic="HTML div tag",
        )
        self.assertEqual(result.intent, "explain")
        self.assertEqual(result.topic, "HTML div tag")

    def test_context_is_preserved(self):
        result = self.engine.understand(
            "Explain more",
            context_topic="Python",
        )
        self.assertEqual(result.context_topic, "Python")

    def test_creator_query_does_not_search(self):
        result = self.engine.understand("Who created you?")
        self.assertEqual(result.intent, "creator")
        self.assertEqual(result.search_target, "none")

    def test_question_uses_local_search_target(self):
        result = self.engine.understand("What is Python?")
        self.assertEqual(result.search_target, "local")

    def test_question_confidence_is_heuristic_value(self):
        result = self.engine.understand("What is Python?")
        self.assertEqual(result.confidence, 0.65)

    def test_entities_are_empty_placeholder(self):
        result = self.engine.understand("What is Python?")
        self.assertEqual(result.entities, ())

    def test_query_plan_is_immutable(self):
        result = self.engine.understand("What is Python?")
        with self.assertRaises(FrozenInstanceError):
            result.topic = "JavaScript"



    def test_full_form_query_extracts_only_the_acronym(self):
        for query in ("full form of ISI", "what is the full form of ISI"):
            with self.subTest(query=query):
                self.assertEqual(self.engine.understand(query).topic, "isi")

    def test_meaning_question_removes_conversational_prefix(self):
        result = self.engine.understand("what do you mean by Gemini")
        self.assertEqual(result.topic, "gemini")

    def test_stand_for_query_extracts_acronym(self):
        result = self.engine.understand("what does NASA stand for")
        self.assertEqual(result.topic, "nasa")

if __name__ == "__main__":
    unittest.main()
