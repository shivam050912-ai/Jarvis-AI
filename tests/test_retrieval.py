import tempfile
import unittest
from pathlib import Path

from memory.stack import StackMemory
from intelligence.knowledge import KnowledgeBase
from memory.retrieval import OfflineRetriever
from memory.text import tokenize


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        db_path = Path(self.temp.name) / "test.db"

        self.memory = StackMemory(db_path)
        self.knowledge = KnowledgeBase(db_path)
        self.retrieval = OfflineRetriever(
            self.memory, self.knowledge
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_knowledge_has_priority(self):
        self.knowledge.save("Python", "General Python knowledge.")
        self.memory.teach("Python", "My personal Python fact.")

        result = self.retrieval.retrieve("Python")

        self.assertEqual(result["source"], "knowledge")
        self.assertEqual(result["item"]["summary"],
                         "General Python knowledge.")

    def test_more_specific_stack_match_wins(self):
        self.knowledge.save("Python", "General Python knowledge.")
        self.memory.teach(
            "Python project",
            "My personal Python project."
        )

        result = self.retrieval.retrieve("Python project")

        self.assertEqual(result["source"], "stack")
        self.assertEqual(result["item"]["topic"], "Python project")

    def test_knowledge_wins_equal_score(self):
        self.knowledge.save("Python", "General Python knowledge.")
        self.memory.teach("Python", "My personal Python fact.")

        result = self.retrieval.retrieve("Python")

        self.assertEqual(result["source"], "knowledge")

    def test_f1_scoring(self):
        item = {"topic": "Python"}
        score = self.retrieval._score(
            "Python quantum physics", item
        )
        self.assertAlmostEqual(score, 0.5)

    def test_weak_partial_match_is_rejected(self):
        self.knowledge.save("Python", "General Python knowledge.")
        self.memory.teach(
            "Python project",
            "My personal project."
        )

        result = self.retrieval.retrieve("Python quantum physics")

        self.assertIsNone(result)

    def test_relevant_partial_match_is_accepted(self):
        self.knowledge.save("Python", "General Python knowledge.")

        result = self.retrieval.retrieve(
            "what is Python programming"
        )

        self.assertIsNotNone(result)
        self.assertEqual(result["source"], "knowledge")

    def test_stack_is_fallback(self):
        self.memory.teach(
            "Personal project codename",
            "JARVIS is my personal project."
        )

        result = self.retrieval.retrieve(
            "Personal project codename"
        )

        self.assertEqual(result["source"], "stack")
        self.assertIn("JARVIS", result["item"]["content"])


    def test_public_retrieval_can_exclude_user_stack_memory(self):
        self.memory.teach("Python project", "My personal project details.")
        result = self.retrieval.retrieve(
            "Python project", include_stack=False
        )
        self.assertIsNone(result)

    def test_retrieve_rejects_non_boolean_stack_policy(self):
        with self.assertRaises(TypeError):
            self.retrieval.retrieve("Python", include_stack="no")

    def test_no_match_returns_none(self):
        result = self.retrieval.retrieve(
            "Quantum astronomy mathematics"
        )
        self.assertIsNone(result)


    def test_shared_tokenization(self):
        result = tokenize("What is HTML <div> tag?")
        self.assertEqual(result, {"html", "div"})

if __name__ == "__main__":
    unittest.main()
