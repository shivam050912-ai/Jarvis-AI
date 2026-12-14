import unittest

from intelligence.documents import DocumentBlock, DocumentIntelligence
from intelligence.information import InformationExtractor


class InformationExtractorTests(unittest.TestCase):
    def setUp(self):
        self.extractor = InformationExtractor()
        self.builder = DocumentIntelligence()

    def build(self, blocks):
        return self.builder.build(
            title="Research",
            source_url="https://example.com/article",
            canonical_url="https://example.com/canonical",
            blocks=blocks,
        )

    def test_extracts_definition(self):
        doc = self.build([
            DocumentBlock("heading", "Biology", 1),
            DocumentBlock(
                "paragraph",
                "Photosynthesis is the process by which plants make food."
            ),
        ])
        results = self.extractor.extract(doc)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].kind, "definition")
        self.assertEqual(results[0].term, "Photosynthesis")
        self.assertIn("plants make food", results[0].definition)

    def test_extracts_definition_from_relevant_page_description(self):
        doc = self.builder.build(
            title="Photosynthesis - Wikipedia",
            source_url="https://example.com/photosynthesis",
            canonical_url="https://example.com/photosynthesis",
            description=(
                "Photosynthesis is the process by which green plants convert "
                "light energy into chemical energy."
            ),
            blocks=[DocumentBlock(
                "paragraph",
                "Embedded within the stroma are stacks of thylakoids (grana), which are the site of photosynthesis.",
            )],
        )
        results = self.extractor.extract(doc)
        definitions = [item for item in results if item.kind == "definition"]
        self.assertEqual(len(definitions), 1)
        self.assertEqual(definitions[0].term, "Photosynthesis")
        self.assertIn("convert light energy", definitions[0].text)
        self.assertEqual(definitions[0].section_title, "Page description")

    def test_rejects_long_incidental_clause_as_definition(self):
        doc = self.builder.build(
            title="Photosynthesis - Wikipedia",
            source_url="https://example.com/photosynthesis",
            canonical_url="https://example.com/photosynthesis",
            blocks=[DocumentBlock(
                "paragraph",
                "Embedded within the stroma are stacks of thylakoids (grana), which are the site of photosynthesis.",
            )],
        )
        results = self.extractor.extract(doc)
        self.assertFalse(any(item.kind == "definition" for item in results))

    def test_extracts_historical_person_identification_as_definition(self):
        doc = self.build([
            DocumentBlock(
                "paragraph",
                "Albert Einstein was a theoretical physicist who developed the theory of relativity.",
            ),
        ])
        results = self.extractor.extract(doc)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].kind, "definition")
        self.assertEqual(results[0].term, "Albert Einstein")

    def test_extracts_subject_led_introductory_definition_candidate(self):
        doc = self.builder.build(
            title="Photosynthesis - Wikipedia",
            source_url="https://example.com/photosynthesis",
            canonical_url="https://example.com/photosynthesis",
            blocks=[DocumentBlock(
                "paragraph",
                "Photosynthesis, a process found in green plants, converts light energy into stored chemical energy.",
            )],
        )
        results = self.extractor.extract(doc)
        self.assertTrue(results)
        self.assertEqual(results[0].kind, "definition")
        self.assertIn("Photosynthesis", results[0].term)

    def test_extracts_key_statement(self):
        doc = self.build([
            DocumentBlock("heading", "Science", 1),
            DocumentBlock(
                "paragraph",
                "Water is important because living organisms need it."
            ),
        ])
        results = self.extractor.extract(doc)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].kind, "key_statement")

    def test_ignores_ordinary_sentence(self):
        doc = self.build([
            DocumentBlock("paragraph", "The sky is blue."),
        ])
        self.assertEqual(self.extractor.extract(doc), ())

    def test_preserves_source_references(self):
        doc = self.build([
            DocumentBlock("heading", "Computing", 1),
            DocumentBlock(
                "paragraph",
                "A variable is a named storage location."
            ),
        ])
        result = self.extractor.extract(doc)[0]
        self.assertEqual(result.source_url, doc.source_url)
        self.assertEqual(result.canonical_url, doc.canonical_url)

    def test_preserves_heading_hierarchy(self):
        doc = self.build([
            DocumentBlock("heading", "Computing", 1),
            DocumentBlock("heading", "Programming", 2),
            DocumentBlock(
                "paragraph",
                "A variable is a named storage location."
            ),
        ])
        result = self.extractor.extract(doc)[0]
        self.assertEqual(
            result.heading_path,
            ("Computing", "Programming"),
        )
        self.assertEqual(result.section_title, "Programming")

    def test_preserves_original_block_index(self):
        doc = self.build([
            DocumentBlock("heading", "Topic", 1),
            DocumentBlock("paragraph", "Ordinary text."),
            DocumentBlock(
                "paragraph",
                "A database is an organized collection of data."
            ),
        ])
        result = self.extractor.extract(doc)[0]
        self.assertEqual(result.block_indices, (2,))

    def test_extracts_multiple_sentences(self):
        doc = self.build([
            DocumentBlock(
                "paragraph",
                "A CPU is the central processing unit. "
                "It is important because it executes instructions."
            ),
        ])
        results = self.extractor.extract(doc)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].kind, "definition")
        self.assertEqual(results[1].kind, "key_statement")

    def test_preserves_list_item_evidence(self):
        doc = self.build([
            DocumentBlock(
                "list_item",
                "For example, variables can store numbers."
            ),
        ])
        results = self.extractor.extract(doc)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].block_indices, (0,))

    def test_definition_score_is_heuristic(self):
        doc = self.build([
            DocumentBlock(
                "paragraph",
                "An algorithm is a sequence of instructions."
            ),
        ])
        result = self.extractor.extract(doc)[0]
        self.assertEqual(result.score, 0.85)

    def test_extracts_explicit_definition_variants(self):
        sentences = [
            "A stack refers to a linear data structure.",
            "A loop means a repeated sequence of instructions.",
            "A constant is defined as a value that does not change.",
            "Compilers are defined as programs that translate code.",
            "A compiler is known as a translation program.",
        ]

        for sentence in sentences:
            with self.subTest(sentence=sentence):
                doc = self.build([DocumentBlock("paragraph", sentence)])
                results = self.extractor.extract(doc)
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0].kind, "definition")

    def test_rejects_non_definition_is_sentences(self):
        sentences = [
            "The sky is blue.",
            "The result is uncertain.",
            "The program is running.",
        ]

        for sentence in sentences:
            with self.subTest(sentence=sentence):
                doc = self.build([DocumentBlock("paragraph", sentence)])
                self.assertEqual(self.extractor.extract(doc), ())

    def test_scores_multiple_key_signals(self):
        doc = self.build([
            DocumentBlock(
                "paragraph",
                "This process is important because it improves reliability."
            ),
        ])
        result = self.extractor.extract(doc)[0]
        self.assertEqual(result.kind, "key_statement")
        self.assertEqual(result.score, 0.85)

    def test_empty_document_returns_no_candidates(self):
        doc = self.build([])
        self.assertEqual(self.extractor.extract(doc), ())

    def test_duplicate_statements_preserve_source_blocks(self):
        sentence = "A variable is a named storage location."
        doc = self.build([
            DocumentBlock("paragraph", sentence),
            DocumentBlock("paragraph", sentence),
        ])
        results = self.extractor.extract(doc)

        self.assertEqual(len(results), 2)
        self.assertEqual(
            [result.block_indices for result in results],
            [(0,), (1,)],
        )

    def test_rejects_non_document_input(self):
        with self.assertRaises(TypeError):
            self.extractor.extract("plain text")


if __name__ == "__main__":
    unittest.main()
