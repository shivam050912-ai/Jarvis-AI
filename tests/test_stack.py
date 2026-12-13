import tempfile
import unittest
from pathlib import Path
from memory.stack import StackMemory
from core.decision import decide

class JARVISTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.memory = StackMemory(
            Path(self.temp.name) / "test.db"
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_teach_and_recall(self):
        self.memory.teach(
            "HTML div tag",
            "A div is a block-level container element."
        )
        result = self.memory.find_best(
            "What is a div tag in HTML?"
        )
        self.assertIsNotNone(result)
        self.assertIn("block-level", result["content"])

    def test_update_existing_fact(self):
        self.memory.teach("Python", "Version one")
        self.memory.teach("Python", "Version two")
        result = self.memory.find_best("Python")
        self.assertEqual(result["content"], "Version two")

    def test_update_preserves_previous_version(self):
        self.memory.teach("Python", "Version one")
        self.memory.teach("Python", "Version two")

        with self.memory.connect() as db:
            rows = db.execute(
                "SELECT content FROM fact_history WHERE topic = ?",
                ("Python",)
            ).fetchall()

        self.assertEqual([row[0] for row in rows], ["Version one"])

    def test_unchanged_content_does_not_create_history(self):
        self.memory.teach("Python", "Version one")
        self.memory.teach("Python", "Version one")

        with self.memory.connect() as db:
            count = db.execute(
                "SELECT COUNT(*) FROM fact_history"
            ).fetchone()[0]

        self.assertEqual(count, 0)

    def test_get_history_returns_previous_versions(self):
        self.memory.teach("Python", "Version one")
        self.memory.teach("Python", "Version two")
        self.memory.teach("Python", "Version three")

        history = self.memory.get_history("python")

        self.assertEqual(
            [item["content"] for item in history],
            ["Version two", "Version one"]
        )

    def test_delete_memory_preserves_history(self):
        self.memory.teach("Python", "Version one")
        self.memory.teach("Python", "Version two")

        self.assertTrue(self.memory.delete("python"))
        self.assertIsNone(self.memory.find_best("Python"))

        history = self.memory.get_history("Python")
        self.assertEqual(
            [item["content"] for item in history],
            ["Version one"]
        )

    def test_delete_missing_memory_returns_false(self):
        self.assertFalse(self.memory.delete("Unknown topic"))

    def test_creator_intent(self):
        intent, _ = decide("Who created you?")
        self.assertEqual(intent, "creator")

if __name__ == "__main__":
    unittest.main()
