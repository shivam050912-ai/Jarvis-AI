"""Tests for the native Android bridge's Library and preference endpoints."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import android_bridge


class FakeDatabase:
    def __init__(self, path):
        self.path = path

    def connect(self):
        return closing(sqlite3.connect(self.path))


class FakeBrain:
    def __init__(self, path):
        self.memory = FakeDatabase(path)
        self.knowledge = FakeDatabase(path)
        self.document_store = FakeDatabase(path)
        self.auto_research = True


class AndroidBridgeTests(unittest.TestCase):
    def test_library_endpoint_returns_actual_database_rows_as_json(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = str(Path(directory) / "jarvis.db")
            with closing(sqlite3.connect(db_path)) as db:
                db.execute("CREATE TABLE facts(topic TEXT, content TEXT, updated_at TEXT)")
                db.execute("INSERT INTO facts VALUES('My project', 'JARVIS notes', '2026-12-15')")
                db.execute("CREATE TABLE knowledge(topic TEXT, summary TEXT, source TEXT, updated_at TEXT)")
                db.execute("INSERT INTO knowledge VALUES('Python', 'A programming language', 'verified_research', '2026-12-14')")
                db.execute("CREATE TABLE documents(title TEXT, description TEXT, source_url TEXT, updated_at TEXT)")
                db.execute("INSERT INTO documents VALUES('Research page', 'A source summary', 'https://example.com', '2026-12-13')")
                db.commit()

            brain = FakeBrain(db_path)
            with patch.object(android_bridge, "_brain", brain):
                payload = json.loads(android_bridge.get_library_items())
                self.assertEqual(len(payload["items"]), 3)
                self.assertEqual(payload["counts"], {"memory": 1, "knowledge": 1, "research": 1})
                self.assertEqual({item["category"] for item in payload["items"]}, {"Stack Memory", "Knowledge", "Research"})


    def test_initialize_preserves_existing_brain_and_music_for_same_app_session(self):
        import os

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ):
            brain = object()
            music = object()
            with patch.object(android_bridge, "_brain", None), \
                 patch.object(android_bridge, "_music", None), \
                 patch.object(android_bridge, "_app_data_dir", None), \
                 patch.object(android_bridge, "_initialized_client_id", None), \
                 patch("core.brain.JARVISBrain", return_value=brain) as brain_factory, \
                 patch("music.MusicPlayer", return_value=music) as music_factory, \
                 patch("music.android_backend.AndroidMedia3Backend"):
                first = android_bridge.initialize(directory, "client-123")
                second = android_bridge.initialize(directory, "client-123")
                self.assertIn("Online music streaming", first)
                self.assertIn("Existing session context", second)
                self.assertIs(android_bridge._brain, brain)
                self.assertIs(android_bridge._music, music)
                brain_factory.assert_called_once()
                music_factory.assert_called_once()

    def test_auto_research_endpoint_updates_the_existing_brain_setting(self):
        brain = type("Brain", (), {"auto_research": True})()
        with patch.object(android_bridge, "_brain", brain):
            self.assertFalse(android_bridge.set_auto_research(False))
            self.assertFalse(brain.auto_research)
            self.assertTrue(android_bridge.set_auto_research(True))
            self.assertTrue(brain.auto_research)


if __name__ == "__main__":
    unittest.main()
