import unittest

from intelligence.documents import DocumentBlock, DocumentIntelligence
from intelligence.chunking import DocumentChunker


class DocumentChunkerTests(unittest.TestCase):
    def setUp(self):
        self.engine = DocumentIntelligence()

    def build(self, blocks):
        return self.engine.build(
            "Research",
            "https://example.com/page",
            blocks,
            canonical_url="https://example.com/article",
        )

    def test_creates_chunk_from_section(self):
        doc = self.build([
            DocumentBlock("heading", "Memory", 1),
            DocumentBlock("paragraph", "Memory stores information."),
        ])
        chunks = DocumentChunker().chunk(doc)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].text, "Memory stores information.")

    def test_combines_small_paragraphs(self):
        doc = self.build([
            DocumentBlock("heading", "Memory", 1),
            DocumentBlock("paragraph", "First paragraph."),
            DocumentBlock("paragraph", "Second paragraph."),
        ])
        chunks = DocumentChunker(100).chunk(doc)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(
            chunks[0].text,
            "First paragraph.\nSecond paragraph.",
        )

    def test_splits_large_content(self):
        doc = self.build([
            DocumentBlock("paragraph", " ".join(["memory"] * 20)),
        ])
        chunks = DocumentChunker(30).chunk(doc)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(c.text) <= 30 for c in chunks))

    def test_preserves_oversized_word_without_duplication(self):
        word = "x" * 80
        doc = self.build([DocumentBlock("paragraph", word)])
        chunks = DocumentChunker(20).chunk(doc)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].text, word)

    def test_oversized_word_is_not_duplicated_with_other_text(self):
        text = "before " + ("x" * 80) + " after"
        doc = self.build([DocumentBlock("paragraph", text)])
        chunks = DocumentChunker(20).chunk(doc)
        recovered = " ".join(chunk.text for chunk in chunks)
        self.assertEqual(recovered, text)

    def test_preserves_all_words_when_splitting(self):
        words = ["word" + str(i) for i in range(30)]
        doc = self.build([DocumentBlock("paragraph", " ".join(words))])
        chunks = DocumentChunker(35).chunk(doc)
        recovered = " ".join(
            word for chunk in chunks for word in chunk.text.split()
        )
        self.assertEqual(recovered, " ".join(words))

    def test_preserves_heading_hierarchy(self):
        doc = self.build([
            DocumentBlock("heading", "Science", 1),
            DocumentBlock("heading", "Memory", 2),
            DocumentBlock("paragraph", "Stores information."),
        ])
        chunk = DocumentChunker().chunk(doc)[0]
        self.assertEqual(chunk.heading_path, ("Science", "Memory"))
        self.assertEqual(chunk.section_title, "Memory")

    def test_preserves_source_references(self):
        doc = self.build([
            DocumentBlock("paragraph", "Research text."),
        ])
        chunk = DocumentChunker().chunk(doc)[0]
        self.assertEqual(chunk.source_url, doc.source_url)
        self.assertEqual(chunk.canonical_url, doc.canonical_url)

    def test_preserves_original_block_indices(self):
        doc = self.build([
            DocumentBlock("heading", "Memory", 1),
            DocumentBlock("paragraph", "First."),
            DocumentBlock("list_item", "Second."),
        ])
        chunks = DocumentChunker().chunk(doc)
        self.assertEqual(chunks[0].block_indices, (1, 2))

    def test_preserves_list_formatting(self):
        doc = self.build([
            DocumentBlock("list_item", "Short term"),
        ])
        chunk = DocumentChunker().chunk(doc)[0]
        self.assertEqual(chunk.text, "- Short term")

    def test_chunk_indices_are_sequential(self):
        doc = self.build([
            DocumentBlock("paragraph", " ".join(["memory"] * 30)),
        ])
        chunks = DocumentChunker(25).chunk(doc)
        self.assertEqual(
            [chunk.index for chunk in chunks],
            list(range(len(chunks))),
        )

    def test_empty_document_returns_no_chunks(self):
        doc = self.build([])
        self.assertEqual(DocumentChunker().chunk(doc), ())

    def test_rejects_invalid_document(self):
        with self.assertRaises(TypeError):
            DocumentChunker().chunk("not a document")

    def test_rejects_invalid_chunk_size(self):
        for value in (0, -1, True, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DocumentChunker(value)


if __name__ == "__main__":
    unittest.main()
