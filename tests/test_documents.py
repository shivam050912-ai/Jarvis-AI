import unittest
from types import SimpleNamespace

from intelligence.documents import (
    DocumentBlock,
    DocumentIntelligence,
)


class DocumentIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = DocumentIntelligence()

    def build(self, blocks, **kwargs):
        return self.engine.build(
            title="Research",
            source_url="https://example.com/page",
            blocks=blocks,
            **kwargs,
        )

    def test_builds_document_from_extraction(self):
        extraction = SimpleNamespace(
            url="https://example.com/page",
            title="Memory Research",
            description="Research description",
            canonical_url="https://example.com/article",
            blocks=(
                DocumentBlock("heading", "Memory", 1),
                DocumentBlock("paragraph", "Stores information."),
            ),
        )
        doc = self.engine.build_from_extraction(extraction)
        self.assertEqual(doc.title, "Memory Research")
        self.assertEqual(doc.source_url, extraction.url)
        self.assertEqual(doc.canonical_url, extraction.canonical_url)
        self.assertEqual(len(doc.sections), 1)
        self.assertEqual(doc.sections[0].content, "Stores information.")

    def test_extraction_without_title_uses_fallback(self):
        extraction = SimpleNamespace(
            url="https://example.com",
            title="",
            description="",
            canonical_url="https://example.com",
            blocks=(),
        )
        doc = self.engine.build_from_extraction(extraction)
        self.assertEqual(doc.title, "Untitled document")

    def test_rejects_invalid_extraction_result(self):
        with self.assertRaises(TypeError):
            self.engine.build_from_extraction(object())

    def test_rejects_non_string_extraction_metadata(self):
        fields = ("url", "title", "description", "canonical_url")
        for field in fields:
            with self.subTest(field=field):
                values = {
                    "url": "https://example.com",
                    "title": "Research",
                    "description": "Description",
                    "canonical_url": "https://example.com",
                    "blocks": (),
                }
                values[field] = None
                with self.assertRaises(TypeError):
                    self.engine.build_from_extraction(SimpleNamespace(**values))

    def test_rejects_empty_extraction_source(self):
        extraction = SimpleNamespace(
            url=" ", title="Research", description="",
            canonical_url="", blocks=(),
        )
        with self.assertRaises(ValueError):
            self.engine.build_from_extraction(extraction)

    def test_rejects_non_iterable_extraction_blocks(self):
        extraction = SimpleNamespace(
            url="https://example.com", title="Research", description="",
            canonical_url="", blocks=None,
        )
        with self.assertRaises(TypeError):
            self.engine.build_from_extraction(extraction)

    def test_falls_back_to_cleaned_text_when_structured_blocks_are_missing(self):
        extraction = SimpleNamespace(
            url="https://example.com/generic",
            title="Generic article",
            description="",
            canonical_url="https://example.com/generic",
            blocks=(),
            text="This article is rendered in generic div containers. It must still be stored for retrieval.",
        )
        document = self.engine.build_from_extraction(extraction)
        self.assertEqual(len(document.blocks), 1)
        self.assertIn("generic div containers", document.blocks[0].text)

    def test_rejects_malformed_extracted_block(self):
        extraction = SimpleNamespace(
            url="https://example.com", title="Research", description="",
            canonical_url="", blocks=(SimpleNamespace(text="Missing kind"),),
        )
        with self.assertRaises(TypeError):
            self.engine.build_from_extraction(extraction)

    def test_rejects_non_string_document_metadata(self):
        with self.assertRaises(TypeError):
            self.engine.build("Research", "https://example.com", [], description=None)
        with self.assertRaises(TypeError):
            self.engine.build(
                "Research", "https://example.com", [],
                canonical_url=None,
            )

    def test_rejects_non_iterable_document_blocks(self):
        with self.assertRaises(TypeError):
            self.engine.build("Research", "https://example.com", None)

    def test_builds_document_metadata(self):
        doc = self.build([], description="A research page")
        self.assertEqual(doc.title, "Research")
        self.assertEqual(doc.description, "A research page")
        self.assertEqual(doc.canonical_url, doc.source_url)

    def test_groups_paragraphs_under_heading(self):
        doc = self.build([
            DocumentBlock("heading", "Memory", 1),
            DocumentBlock("paragraph", "Memory stores information."),
            DocumentBlock("paragraph", "Memory can be recalled."),
        ])
        self.assertEqual(len(doc.sections), 1)
        self.assertEqual(doc.sections[0].title, "Memory")
        self.assertIn("Memory stores information.", doc.sections[0].content)
        self.assertEqual(doc.sections[0].block_indices, (0, 1, 2))

    def test_preserves_nested_heading_path(self):
        doc = self.build([
            DocumentBlock("heading", "Science", 1),
            DocumentBlock("heading", "Memory", 2),
            DocumentBlock("paragraph", "Stores information."),
            DocumentBlock("heading", "Recall", 3),
            DocumentBlock("paragraph", "Retrieves information."),
        ])
        self.assertEqual(doc.sections[1].heading_path, ("Science", "Memory"))
        self.assertEqual(
            doc.sections[2].heading_path,
            ("Science", "Memory", "Recall"),
        )

    def test_new_heading_closes_previous_section(self):
        doc = self.build([
            DocumentBlock("heading", "First", 1),
            DocumentBlock("paragraph", "One"),
            DocumentBlock("heading", "Second", 1),
            DocumentBlock("paragraph", "Two"),
        ])
        self.assertEqual(len(doc.sections), 2)
        self.assertEqual(doc.sections[0].content, "One")
        self.assertEqual(doc.sections[1].content, "Two")

    def test_heading_level_replaces_same_and_deeper_levels(self):
        doc = self.build([
            DocumentBlock("heading", "A", 1),
            DocumentBlock("heading", "B", 2),
            DocumentBlock("heading", "C", 3),
            DocumentBlock("heading", "D", 2),
            DocumentBlock("paragraph", "Text"),
        ])
        self.assertEqual(doc.sections[-1].heading_path, ("A", "D"))

    def test_supports_document_without_headings(self):
        doc = self.build([
            DocumentBlock("paragraph", "Opening text"),
            DocumentBlock("list_item", "First item"),
        ])
        self.assertEqual(len(doc.sections), 1)
        self.assertEqual(doc.sections[0].title, "Introduction")
        self.assertIn("- First item", doc.sections[0].content)

    def test_preserves_source_references(self):
        doc = self.build(
            [DocumentBlock("heading", "Topic", 1)],
            canonical_url="https://example.com/canonical",
        )
        section = doc.sections[0]
        self.assertEqual(section.source_url, doc.source_url)
        self.assertEqual(section.canonical_url, doc.canonical_url)

    def test_preserves_original_blocks(self):
        blocks = (DocumentBlock("paragraph", "Text"),)
        doc = self.build(blocks)
        self.assertEqual(doc.blocks, blocks)

    def test_rejects_invalid_block_type(self):
        with self.assertRaises(ValueError):
            DocumentBlock("image", "Picture")

    def test_rejects_invalid_heading_level(self):
        with self.assertRaises(ValueError):
            DocumentBlock("heading", "Bad", 7)

    def test_rejects_empty_block_text(self):
        with self.assertRaises(ValueError):
            DocumentBlock("paragraph", "  ")

    def test_rejects_missing_title(self):
        with self.assertRaises(ValueError):
            self.engine.build("", "https://example.com", [])

    def test_rejects_missing_source(self):
        with self.assertRaises(ValueError):
            self.engine.build("Title", "", [])

    def test_rejects_non_document_blocks(self):
        with self.assertRaises(TypeError):
            self.build(["plain text"])


if __name__ == "__main__":
    unittest.main()
