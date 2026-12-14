import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from intelligence.chunking import DocumentChunk
from intelligence.document_store import DocumentStore


class DocumentStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = DocumentStore(
            Path(self.temp.name) / "test.db"
        )

    def tearDown(self):
        self.temp.cleanup()

    def result(self, text="A variable stores a value."):
        document = SimpleNamespace(
            title="Python Research",
            source_url="https://example.com/page",
            canonical_url="https://example.com/canonical",
            description="Research about Python.",
        )
        chunk = DocumentChunk(
            index=0,
            section_index=0,
            section_title="Variables",
            heading_path=("Python", "Variables"),
            text=text,
            block_indices=(1, 2),
            source_url=document.source_url,
            canonical_url=document.canonical_url,
        )
        return SimpleNamespace(
            document=document,
            chunks=(chunk,),
            candidates=(),
        )

    def test_save_document_and_chunks(self):
        document_id = self.store.save(self.result())

        self.assertGreater(document_id, 0)
        self.assertEqual(self.store.count_documents(), 1)
        self.assertEqual(self.store.count_chunks(), 1)

    def test_retrieves_relevant_chunk(self):
        self.store.save(self.result())

        results = self.store.find_chunks("Python variable value")

        self.assertEqual(len(results), 1)
        self.assertIn("variable", results[0]["text"])
        self.assertEqual(results[0]["heading_path"],
                         ("Python", "Variables"))

    def test_preserves_source_metadata(self):
        self.store.save(self.result())

        result = self.store.find_chunks("variable")[0]

        self.assertEqual(
            result["source_url"],
            "https://example.com/page"
        )
        self.assertEqual(
            result["canonical_url"],
            "https://example.com/canonical"
        )
        self.assertEqual(result["block_indices"], (1, 2))

    def test_same_canonical_url_updates_document(self):
        first_id = self.store.save(self.result("Old information."))

        second = self.result("Updated information.")
        second.document = SimpleNamespace(
            title="Updated Python Research",
            source_url="https://example.com/new-page",
            canonical_url="https://example.com/canonical",
            description="Updated description.",
        )
        second.chunks = (
            DocumentChunk(
                0, 0, "Updates", ("Python",),
                "Updated information.", (3,),
                second.document.source_url,
                second.document.canonical_url,
            ),
        )

        second_id = self.store.save(second)

        self.assertEqual(first_id, second_id)
        self.assertEqual(self.store.count_documents(), 1)
        self.assertEqual(self.store.count_chunks(), 1)
        self.assertEqual(
            self.store.find_chunks("updated")[0]["text"],
            "Updated information."
        )
        self.assertEqual(
            self.store.find_chunks("old"),
            []
        )

    def test_empty_document_is_stored(self):
        result = self.result()
        result.chunks = ()

        self.store.save(result)

        self.assertEqual(self.store.count_documents(), 1)
        self.assertEqual(self.store.count_chunks(), 0)

    def test_empty_update_does_not_erase_existing_chunks(self):
        document_id = self.store.save(self.result("Existing useful information."))
        empty = self.result()
        empty.chunks = ()
        empty.document = SimpleNamespace(
            title="Broken new title",
            source_url="https://example.com/empty-update",
            canonical_url="https://example.com/canonical",
            description="Empty page",
        )
        self.store.save(empty)
        self.assertEqual(self.store.count_documents(), 1)
        self.assertEqual(self.store.count_chunks(), 1)
        self.assertEqual(
            self.store.find_chunks("useful information")[0]["text"],
            "Existing useful information.",
        )
        saved_document = self.store.get_document(document_id)
        self.assertEqual(saved_document["title"], "Python Research")
        self.assertEqual(saved_document["source_url"], "https://example.com/page")

    def test_document_metadata_lookup(self):
        document_id = self.store.save(self.result())

        document = self.store.get_document(document_id)

        self.assertEqual(document["title"], "Python Research")
        self.assertEqual(
            document["canonical_url"],
            "https://example.com/canonical"
        )


    def test_uses_separate_full_text_index_database(self):
        self.assertNotEqual(
            self.store.database.db_path,
            self.store.index_database.db_path,
        )
        self.assertTrue(self.store._fts5_available)

    def test_full_text_index_returns_bm25_ranked_results(self):
        self.store.save(self.result("A variable stores a value."))
        results = self.store.find_chunks("Python variable value")
        self.assertTrue(results)
        self.assertIn("bm25_score", results[0])
        self.assertGreaterEqual(results[0]["bm25_score"], 0.0)

    def test_full_text_index_updates_after_document_reingestion(self):
        self.store.save(self.result("Old reusable block content."))
        updated = self.result("New function implementation details.")
        self.store.save(updated)
        self.assertEqual(self.store.find_chunks("reusable block"), [])
        results = self.store.find_chunks("function implementation")
        self.assertTrue(results)
        self.assertIn("New function implementation", results[0]["text"])

    def test_full_text_index_survives_store_reinitialization(self):
        self.store.save(self.result("A variable stores a value."))
        reopened = DocumentStore(self.store.database.db_path)
        results = reopened.find_chunks("Python variable value")
        self.assertTrue(results)
        self.assertIn("variable", results[0]["text"].lower())


    def test_does_not_add_index_queue_to_primary_database(self):
        with self.store.connect() as db:
            names = {
                row[0] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        self.assertNotIn("document_index_queue", names)

    def test_external_ingestion_transaction_is_indexed_after_commit(self):
        with self.store.connect() as db:
            document_id = self.store.save(
                self.result("Externally committed indexed phrase."),
                connection=db,
            )
        results = self.store.find_chunks("externally committed phrase")
        self.assertTrue(results)
        self.assertEqual(results[0]["document_id"], document_id)

    def test_index_fingerprint_detects_same_count_content_change(self):
        self.store.save(self.result("Original obsolete content."))
        with self.store.connect() as db:
            db.execute(
                "UPDATE document_chunks SET text = ? WHERE document_id = ?",
                ("Replacement indexed content.", 1),
            )
        reopened = DocumentStore(self.store.database.db_path)
        self.assertEqual(reopened.find_chunks("original obsolete"), [])
        results = reopened.find_chunks("replacement indexed")
        self.assertTrue(results)
        self.assertIn("Replacement indexed", results[0]["text"])

    def test_like_fallback_remains_available(self):
        self.store.save(self.result("Fallback search stores a value."))
        self.store._fts5_available = False
        results = self.store.find_chunks("fallback search value")
        self.assertTrue(results)
        self.assertIn("Fallback search", results[0]["text"])

    def test_invalid_limit_is_rejected(self):
        with self.assertRaises(ValueError):
            self.store.find_chunks("Python", limit=0)

    def test_invalid_result_is_rejected(self):
        with self.assertRaises(TypeError):
            self.store.save(object())

    def test_marks_unchanged_document_checked_without_rewriting_chunks(self):
        document_id = self.store.save(self.result("Stable indexed information."))
        self.store.mark_document_checked(
            document_id,
            "2026-12-14T12:00:00+00:00",
            etag='"v2"',
            http_last_modified="Mon, 14 Dec 2026 12:00:00 GMT",
        )
        document = self.store.get_document(document_id)
        self.assertEqual(document["fetched_at"], "2026-12-14T12:00:00+00:00")
        self.assertEqual(document["etag"], '"v2"')
        self.assertEqual(
            document["http_last_modified"],
            "Mon, 14 Dec 2026 12:00:00 GMT",
        )
        self.assertIn("Stable indexed information", self.store.find_chunks("stable indexed information")[0]["text"])


if __name__ == "__main__":
    unittest.main()
