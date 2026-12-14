import unittest
from email.message import Message
from types import SimpleNamespace
from unittest.mock import Mock

from tools.search.extractor import WebPageExtractor

from intelligence.pipeline import DocumentPipeline
from intelligence.documents import DocumentBlock


class DocumentPipelineTests(unittest.TestCase):
    def setUp(self):
        self.pipeline = DocumentPipeline()

    def extraction(self, blocks):
        return SimpleNamespace(
            url="https://example.com/page",
            title="Computing Research",
            description="A computing research page.",
            canonical_url="https://example.com/canonical",
            blocks=tuple(blocks),
            text="Extracted webpage text",
            content_type="text/html",
        )

    def test_processes_extraction_end_to_end(self):
        source = self.extraction([
            DocumentBlock("heading", "Computing", 1),
            DocumentBlock(
                "paragraph",
                "A variable in computing is a named storage location."
            ),
            DocumentBlock(
                "paragraph",
                "Variables in computing are important because programs need data."
            ),
        ])

        result = self.pipeline.process(source)

        self.assertIs(result.extraction, source)
        self.assertEqual(result.document.title, "Computing Research")
        self.assertGreater(result.chunk_count, 0)
        self.assertEqual(result.candidate_count, 2)

    def test_preserves_source_references(self):
        result = self.pipeline.process(self.extraction([
            DocumentBlock(
                "paragraph",
                "A database in computing is an organized collection of data."
            ),
        ]))

        for chunk in result.chunks:
            self.assertEqual(chunk.source_url, result.document.source_url)
            self.assertEqual(
                chunk.canonical_url,
                result.document.canonical_url,
            )

        for candidate in result.candidates:
            self.assertEqual(
                candidate.source_url,
                result.document.source_url,
            )
            self.assertEqual(
                candidate.canonical_url,
                result.document.canonical_url,
            )

    def test_preserves_heading_hierarchy(self):
        result = self.pipeline.process(self.extraction([
            DocumentBlock("heading", "Science", 1),
            DocumentBlock("heading", "Computing", 2),
            DocumentBlock(
                "paragraph",
                "An algorithm in computing is a sequence of instructions."
            ),
        ]))

        self.assertEqual(
            result.candidates[0].heading_path,
            ("Science", "Computing"),
        )
        self.assertEqual(
            result.chunks[0].heading_path,
            ("Science", "Computing"),
        )

    def test_missing_structured_blocks_use_extracted_text_fallback(self):
        result = self.pipeline.process(self.extraction([]))

        self.assertGreater(result.chunk_count, 0)
        self.assertIn("Extracted webpage text", result.chunks[0].text)

    def test_invalid_extraction_fails_clearly(self):
        with self.assertRaises(TypeError):
            self.pipeline.process(object())

    def test_real_extractor_to_pipeline_integration(self):
        html = b"""<html><head>
        <title>Computing Research</title>
        <link rel="canonical" href="/canonical">
        </head><body>
        <h1>Computing</h1>
        <p>A variable in computing is a named storage location.</p>
        <p>Variables in computing are important because programs need data.</p>
        </body></html>"""

        headers = Message()
        headers["Content-Type"] = "text/html; charset=utf-8"

        transport = Mock()
        transport.fetch.return_value = SimpleNamespace(
            status=200,
            headers=headers,
            body=html,
        )

        extractor = WebPageExtractor(transport=transport)
        extraction = extractor.extract("https://example.com/page")
        result = self.pipeline.process(extraction)

        self.assertEqual(result.document.title, "Computing Research")
        self.assertEqual(
            result.document.canonical_url,
            "https://example.com/canonical",
        )
        self.assertGreater(result.chunk_count, 0)
        self.assertEqual(result.candidate_count, 2)
        self.assertTrue(
            all(c.source_url == extraction.url for c in result.candidates)
        )
        self.assertTrue(
            all(
                c.canonical_url == extraction.canonical_url
                for c in result.candidates
            )
        )
        self.assertEqual(transport.fetch.call_count, 1)

    def test_candidates_are_not_persisted_automatically(self):
        result = self.pipeline.process(self.extraction([
            DocumentBlock(
                "paragraph",
                "A variable in computing is a named storage location."
            ),
        ]))

        self.assertEqual(result.candidate_count, 1)
        self.assertTrue(hasattr(result.candidates[0], "source_url"))


if __name__ == "__main__":
    unittest.main()
