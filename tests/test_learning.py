import tempfile
import unittest
from pathlib import Path

from intelligence.knowledge import KnowledgeBase
from intelligence.learning import LearningSession
from core.decision import decide


class LearningTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "learning.db"
        self.knowledge = KnowledgeBase(self.db)
        self.session = LearningSession()

    def tearDown(self):
        self.temp.cleanup()

    def complete_session(self):
        self.session.start("Test topic")
        answers = [
            "A test topic is an example concept.",
            "It is used for testing.",
            "example syntax",
            "This example demonstrates the topic.",
            "Use it when learning.",
            "Remember its limitations."
        ]

        for answer in answers:
            result = self.session.accept(answer, self.knowledge)

        return result

    def test_knowledge_update_preserves_previous_version(self):
        self.knowledge.save("Python", "Version one")
        self.knowledge.save("Python", "Version two")

        with self.knowledge.connect() as db:
            rows = db.execute(
                "SELECT summary FROM knowledge_history WHERE topic = ?",
                ("Python",)
            ).fetchall()

        self.assertEqual([row[0] for row in rows], ["Version one"])

    def test_unchanged_knowledge_does_not_create_history(self):
        self.knowledge.save("Python", "Version one")
        self.knowledge.save("Python", "Version one")

        with self.knowledge.connect() as db:
            count = db.execute(
                "SELECT COUNT(*) FROM knowledge_history"
            ).fetchone()[0]

        self.assertEqual(count, 0)

    def test_knowledge_history_returns_previous_versions_newest_first(self):
        self.knowledge.save("Python", "Version one")
        self.knowledge.save("Python", "Version two")
        self.knowledge.save("Python", "Version three")

        history = self.knowledge.get_history("python")

        self.assertEqual(
            [item["summary"] for item in history],
            ["Version two", "Version one"]
        )

    def test_knowledge_history_for_unknown_topic_is_empty(self):
        self.assertEqual(self.knowledge.get_history("Unknown"), [])

    def test_knowledge_delete_preserves_history(self):
        self.knowledge.save("Python", "Version one")
        self.knowledge.save("Python", "Version two")

        self.assertTrue(self.knowledge.delete("python"))
        self.assertIsNone(self.knowledge.find("Python"))
        self.assertEqual(
            [item["summary"] for item in self.knowledge.get_history("Python")],
            ["Version one"]
        )

    def test_knowledge_delete_missing_topic_returns_false(self):
        self.assertFalse(self.knowledge.delete("Unknown"))

    def test_knowledge_source_is_returned(self):
        self.knowledge.save("Python", "A programming language.")
        self.assertEqual(
            self.knowledge.find("Python")["source"],
            "user_taught"
        )

    def test_new_knowledge_base_has_no_seeded_answer_content(self):
        self.assertIsNone(self.knowledge.find("HTML div tag"))
        with self.knowledge.connect() as db:
            count = db.execute("SELECT COUNT(*) FROM knowledge").fetchone()[0]
        self.assertEqual(count, 0)

    def test_knowledge_history_preserves_source(self):
        self.knowledge.save("Python", "Version one")
        self.knowledge.save(
            "Python", "Version two", source="verified_research"
        )
        self.assertEqual(
            self.knowledge.get_history("Python")[0]["source"],
            "user_taught"
        )
        self.assertEqual(
            self.knowledge.find("Python")["source"],
            "verified_research"
        )

    def test_invalid_knowledge_source_is_rejected(self):
        with self.assertRaises(ValueError):
            self.knowledge.save(
                "Python", "Test", source="unverified_research"
            )

    def test_knowledge_starts_needing_review(self):
        self.knowledge.save("Review topic", "Test summary")
        status = self.knowledge.get_review_status("Review topic")
        self.assertEqual(status["review_status"], "needs_review")
        self.assertIsNone(status["reviewed_at"])

    def test_mark_knowledge_reviewed(self):
        self.knowledge.save("Review topic", "Test summary")
        self.assertTrue(self.knowledge.mark_reviewed("Review topic"))
        status = self.knowledge.get_review_status("Review topic")
        self.assertEqual(status["review_status"], "reviewed")
        self.assertIsNotNone(status["reviewed_at"])

    def test_review_unknown_topic_returns_false(self):
        self.assertFalse(self.knowledge.mark_reviewed("Missing topic"))
        self.assertIsNone(self.knowledge.get_review_status("Missing topic"))

    def test_review_methods_reject_blank_topics(self):
        with self.assertRaises(ValueError):
            self.knowledge.mark_reviewed(" ")
        with self.assertRaises(ValueError):
            self.knowledge.get_review_status(" ")

    def test_changed_knowledge_requires_new_review(self):
        self.knowledge.save("Review topic", "Version one")
        self.knowledge.mark_reviewed("Review topic")
        self.knowledge.save("Review topic", "Version two")
        status = self.knowledge.get_review_status("Review topic")
        self.assertEqual(status["review_status"], "needs_review")
        self.assertIsNone(status["reviewed_at"])

    def test_unchanged_knowledge_preserves_review_status(self):
        self.knowledge.save("Review topic", "Same content")
        self.knowledge.mark_reviewed("Review topic")
        self.knowledge.save("Review topic", "Same content")
        status = self.knowledge.get_review_status("Review topic")
        self.assertEqual(status["review_status"], "reviewed")
        self.assertIsNotNone(status["reviewed_at"])

    def test_legacy_database_migration_preserves_knowledge(self):
        import sqlite3
        from contextlib import closing

        legacy_db = Path(self.temp.name) / "legacy.db"
        with closing(sqlite3.connect(legacy_db)) as db:
            with db:
                db.execute("""
                    CREATE TABLE knowledge (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        topic TEXT NOT NULL UNIQUE COLLATE NOCASE,
                        summary TEXT NOT NULL,
                        purpose TEXT DEFAULT '',
                        syntax TEXT DEFAULT '',
                        example TEXT DEFAULT '',
                        when_to_use TEXT DEFAULT '',
                        cautions TEXT DEFAULT '',
                        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                db.execute("""
                    CREATE TABLE knowledge_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        topic TEXT NOT NULL,
                        summary TEXT NOT NULL,
                        purpose TEXT NOT NULL,
                        syntax TEXT NOT NULL,
                        example TEXT NOT NULL,
                        when_to_use TEXT NOT NULL,
                        cautions TEXT NOT NULL,
                        archived_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                db.execute(
                    "INSERT INTO knowledge (topic, summary) VALUES (?, ?)",
                    ("Legacy topic", "Preserved summary")
                )

        migrated = KnowledgeBase(legacy_db)
        result = migrated.find("Legacy topic")
        status = migrated.get_review_status("Legacy topic")

        self.assertEqual(result["summary"], "Preserved summary")
        self.assertEqual(result["source"], "legacy_unknown")
        self.assertEqual(status["review_status"], "needs_review")
        self.assertIsNone(status["reviewed_at"])

    def test_learn_command(self):
        intent, topic = decide("learn CSS flexbox")
        self.assertEqual(intent, "learn_topic")
        self.assertEqual(topic, "CSS flexbox")

    def test_exit_command(self):
        intent, _ = decide("exit")
        self.assertEqual(intent, "exit")

        intent, _ = decide("exit!")
        self.assertEqual(intent, "exit")

    def test_learning_requires_confirmation(self):
        saved, message, topic = self.complete_session()

        self.assertFalse(saved)
        self.assertIn("REVIEW", message)
        self.assertIsNone(self.knowledge.find("Test topic"))

        saved, message, topic = self.session.accept(
            "save", self.knowledge
        )

        self.assertTrue(saved)
        self.assertEqual(topic, "Test topic")
        self.assertIsNotNone(self.knowledge.find("Test topic"))

    def test_question_is_not_saved_as_an_answer(self):
        self.session.start("CSS flexbox")

        saved, message, topic = self.session.accept(
            "what is CSS flexbox", self.knowledge
        )

        self.assertFalse(saved)
        self.assertIn("question or command", message)
        self.assertEqual(self.session.index, 0)
        self.assertIsNone(self.knowledge.find("CSS flexbox"))

    def test_command_is_not_saved_as_an_answer(self):
        self.session.start("CSS flexbox")

        saved, message, topic = self.session.accept(
            "learn CSS flexbox", self.knowledge
        )

        self.assertFalse(saved)
        self.assertEqual(self.session.index, 0)

    def test_edit_field_before_saving(self):
        self.complete_session()

        saved, message, topic = self.session.accept(
            "edit syntax", self.knowledge
        )

        self.assertFalse(saved)
        self.assertIn("Editing Syntax", message)

        saved, message, topic = self.session.accept(
            "display: flex; gap: 10px;", self.knowledge
        )

        self.assertFalse(saved)
        self.assertIn("REVIEW", message)
        self.assertIsNone(self.knowledge.find("Test topic"))

        saved, message, topic = self.session.accept(
            "save", self.knowledge
        )

        self.assertTrue(saved)
        result = self.knowledge.find("Test topic")
        self.assertEqual(result["syntax"], "display: flex; gap: 10px;")

    def test_required_summary_cannot_be_skipped(self):
        self.session.start("Another topic")

        saved, message, topic = self.session.accept(
            "skip", self.knowledge
        )

        self.assertFalse(saved)
        self.assertIn("required", message.lower())
        self.assertEqual(self.session.index, 0)

    def test_optional_field_can_be_skipped(self):
        self.session.start("Optional test")

        self.session.accept("A valid definition.", self.knowledge)
        saved, message, topic = self.session.accept(
            "skip", self.knowledge
        )

        self.assertFalse(saved)
        self.assertEqual(self.session.index, 2)


if __name__ == "__main__":
    unittest.main()
