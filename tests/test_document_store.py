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

    def test_document_metadata_lookup(self):
        document_id = self.store.save(self.result())

        document = self.store.get_document(document_id)

        self.assertEqual(document["title"], "Python Research")
        self.assertEqual(
            document["canonical_url"],
            "https://example.com/canonical"
        )

    def test_invalid_limit_is_rejected(self):
        with self.assertRaises(ValueError):
            self.store.find_chunks("Python", limit=0)

    def test_invalid_result_is_rejected(self):
        with self.assertRaises(TypeError):
            self.store.save(object())


if __name__ == "__main__":
    unittest.main()
