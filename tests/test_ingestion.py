import tempfile
import unittest
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from tools.search.extractor import WebPageExtractor
from core.brain import JARVISBrain
from intelligence.document_store import DocumentStore
from intelligence.ingestion import DocumentIngestion
from intelligence.research_engine import DeepResearchEngine
from tools.search.base import SearchConnector, SearchResult
from tools.search.manager import SearchManager
from tools.search.quality import SearchQuality


class DocumentIngestionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = DocumentStore(
            Path(self.temp.name) / "ingestion.db"
        )

        html = b"""<html><head>
        <title>Python Research</title>
        <meta name="description" content="Research about Python">
        <link rel="canonical" href="/python">
        </head><body>
        <h1>Python</h1>
        <p>In Python, a variable is a named storage location.</p>
        <p>Variables are important because programs need data.</p>
        </body></html>"""

        headers = Message()
        headers["Content-Type"] = "text/html; charset=utf-8"

        self.transport = Mock()
        self.transport.fetch.return_value = SimpleNamespace(
            status=200,
            headers=headers,
            body=html,
        )

        self.extractor = WebPageExtractor(
            transport=self.transport
        )
        self.ingestion = DocumentIngestion(
            extractor=self.extractor,
            store=self.store,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_ingests_url_end_to_end(self):
        result = self.ingestion.ingest_url(
            "https://example.com/page"
        )

        self.assertGreater(result.document_id, 0)
        self.assertEqual(result.extraction.title, "Python Research")
        self.assertGreater(result.chunk_count, 0)
        self.assertGreater(result.candidate_count, 0)
        self.assertEqual(self.store.count_documents(), 1)
        self.assertGreater(self.store.count_chunks(), 0)
        self.assertEqual(self.transport.fetch.call_count, 1)

    def test_ingestion_persists_evidence_candidates(self):
        result = self.ingestion.ingest_url(
            "https://example.com/page"
        )

        evidence = self.ingestion.evidence_store.get_for_document(
            result.document_id
        )

        self.assertGreater(len(evidence), 0)
        self.assertEqual(
            evidence[0]["document_title"],
            "Python Research",
        )
        self.assertEqual(
            evidence[0]["verification_status"],
            "unverified",
        )
        self.assertEqual(
            evidence[0]["source_url"],
            "https://example.com/page",
        )

    def test_repeated_ingestion_does_not_duplicate_evidence(self):
        first = self.ingestion.ingest_url(
            "https://example.com/page"
        )
        first_count = self.ingestion.evidence_store.count()

        second = self.ingestion.ingest_url(
            "https://example.com/page"
        )

        self.assertEqual(first.document_id, second.document_id)
        self.assertGreater(first_count, 0)
        self.assertEqual(
            self.ingestion.evidence_store.count(),
            first_count,
        )

    def test_updated_document_preserves_old_evidence(self):
        first = self.ingestion.ingest_url(
            "https://example.com/page"
        )
        old_evidence = self.ingestion.evidence_store.get_for_document(
            first.document_id
        )
        old_texts = {item["text"] for item in old_evidence}

        self.assertTrue(old_texts)

        original = self.transport.fetch.return_value
        updated_html = original.body.replace(
            b"In Python, a variable is a named storage location.",
            b"A Python function is a reusable block of Python instructions.",
        )
        self.transport.fetch.return_value = SimpleNamespace(
            status=original.status,
            headers=original.headers,
            body=updated_html,
        )

        second = self.ingestion.ingest_url(
            "https://example.com/page"
        )
        current_evidence = self.ingestion.evidence_store.get_for_document(
            second.document_id
        )
        current_texts = {item["text"] for item in current_evidence}

        self.assertEqual(first.document_id, second.document_id)
        self.assertTrue(old_texts.issubset(current_texts))
        self.assertTrue(
            any("reusable block" in text.lower() for text in current_texts)
        )
        self.assertEqual(self.store.count_documents(), 1)
        updated_chunk = self.store.find_chunks("reusable block")[0]["text"]
        self.assertIn(
            "A Python function is a reusable block of Python instructions.",
            updated_chunk,
        )

    def test_saved_chunks_are_retrievable(self):
        self.ingestion.ingest_url(
            "https://example.com/page"
        )

        results = self.store.find_chunks("Python variables")

        self.assertTrue(results)
        self.assertIn("variable", results[0]["text"].lower())
        self.assertEqual(
            results[0]["source_url"],
            "https://example.com/page",
        )
        self.assertEqual(
            results[0]["canonical_url"],
            "https://example.com/python",
        )

    def test_returns_document_metadata(self):
        result = self.ingestion.ingest_url(
            "https://example.com/page"
        )

        document = self.store.get_document(result.document_id)

        self.assertEqual(document["title"], "Python Research")
        self.assertEqual(
            document["canonical_url"],
            "https://example.com/python",
        )

    def test_candidates_are_not_saved_as_knowledge(self):
        result = self.ingestion.ingest_url(
            "https://example.com/page"
        )

        self.assertGreater(result.candidate_count, 0)
        self.assertEqual(self.store.count_documents(), 1)
        self.assertTrue(
            all(
                hasattr(candidate, "source_url")
                for candidate in result.processing.candidates
            )
        )

    def test_extraction_failure_does_not_save_document(self):
        self.transport.fetch.side_effect = ValueError(
            "Extraction failed"
        )

        with self.assertRaises(ValueError):
            self.ingestion.ingest_url(
                "https://example.com/page"
            )

        self.assertEqual(self.store.count_documents(), 0)
        self.assertEqual(self.store.count_chunks(), 0)

    def test_extracted_document_reaches_brain_through_rag(self):
        db_path = Path(self.temp.name) / "brain.db"
        brain = JARVISBrain(
            db_path=db_path,
            auto_research=False,
            wikipedia_db_path=Path(self.temp.name) / "wikipedia-fixture-not-present.sqlite",
        )
        ingestion = DocumentIngestion(
            extractor=self.extractor,
            store=brain.document_store,
        )

        ingested = ingestion.ingest_url("https://example.com/page")
        intent, answer = brain.process(
            "What do you know about Python?"
        )

        self.assertGreater(ingested.document_id, 0)
        self.assertEqual(intent, "question")
        self.assertIn("Python Research", answer)
        self.assertIn("https://example.com/page", answer)
        self.assertIn("not yet been independently verified", answer)

    def test_document_title_cannot_make_an_unrelated_section_answer_relevant(self):
        db_path = Path(self.temp.name) / "competing-brain.db"
        brain = JARVISBrain(
            db_path=db_path,
            auto_research=False,
            wikipedia_db_path=Path(self.temp.name) / "wikipedia-fixture-not-present.sqlite",
        )
        ingestion = DocumentIngestion(
            extractor=self.extractor,
            store=brain.document_store,
        )

        ingestion.ingest_url("https://example.com/python")
        original = self.transport.fetch.return_value
        competing_html = b"""<html><head>
        <title>Python 3.10.4 documentation</title>
        </head><body>
        <h1>platform</h1>
        <p>Platform access lets applications interact with the operating system.</p>
        </body></html>"""
        self.transport.fetch.return_value = SimpleNamespace(
            status=original.status,
            headers=original.headers,
            body=competing_html,
        )
        ingestion.ingest_url("https://example.com/platform")

        intent, answer = brain.process(
            "What do you know about Python?"
        )

        self.assertEqual(intent, "question")
        self.assertIn("In Python, a variable is a named storage location", answer)
        self.assertNotIn("Platform access lets applications", answer)
        self.assertIn("Python Research", answer)

    def test_empty_reingestion_does_not_erase_existing_chunks(self):
        from tools.search.extractor import ExtractionResult
        initial = self.ingestion.ingest_url("https://example.com/page")
        existing_chunks = self.store.count_chunks()
        self.assertGreater(existing_chunks, 0)

        empty = ExtractionResult(
            url="https://example.com/page",
            title="Python Research",
            description="",
            text="",
            content_type="text/html",
            canonical_url="https://example.com/python",
            blocks=(),
        )
        with self.assertRaisesRegex(ValueError, "no usable text"):
            self.ingestion.ingest_extraction(empty)

        self.assertEqual(self.store.count_documents(), 1)
        self.assertEqual(self.store.count_chunks(), existing_chunks)
        self.assertEqual(self.store.get_document(initial.document_id)["title"], "Python Research")

    def test_claim_link_failure_rolls_back_all_ingestion_data(self):
        self.ingestion.claim_store.link_evidence = Mock(
            side_effect=RuntimeError("Claim linking failed")
        )

        with self.assertRaises(RuntimeError):
            self.ingestion.ingest_url(
                "https://example.com/page"
            )

        self.assertEqual(self.store.count_documents(), 0)
        self.assertEqual(self.store.count_chunks(), 0)
        self.assertEqual(self.ingestion.evidence_store.count(), 0)
        self.assertEqual(self.ingestion.claim_store.count(), 0)
        self.assertEqual(self.ingestion.claim_store.count_links(), 0)

    def test_evidence_failure_rolls_back_document_and_chunks(self):
        class FailingEvidenceStore:
            def save_candidates(self, *args, **kwargs):
                raise RuntimeError("Evidence persistence failed")

        ingestion = DocumentIngestion(
            extractor=self.extractor,
            store=self.store,
            evidence_store=FailingEvidenceStore(),
        )

        with self.assertRaises(RuntimeError):
            ingestion.ingest_url("https://example.com/page")

        self.assertEqual(self.store.count_documents(), 0)
        self.assertEqual(self.store.count_chunks(), 0)

    def test_pipeline_failure_does_not_save_document(self):
        pipeline = Mock()
        pipeline.process.side_effect = ValueError(
            "Processing failed"
        )
        ingestion = DocumentIngestion(
            extractor=self.extractor,
            pipeline=pipeline,
            store=self.store,
        )

        with self.assertRaises(ValueError):
            ingestion.ingest_url(
                "https://example.com/page"
            )

        self.assertEqual(self.store.count_documents(), 0)
        self.assertEqual(self.store.count_chunks(), 0)


    def test_deep_research_persists_verification_history(self):
        class Connector(SearchConnector):
            name = "integration_test"

            def search(self, query):
                return [
                    SearchResult(
                        "Python Research",
                        "https://example.com/page",
                        "Python variables and programming",
                    )
                ]

        manager = SearchManager(
            quality=SearchQuality(min_score=0)
        )
        manager.register(Connector())

        engine = DeepResearchEngine(
            search_manager=manager,
            ingestion=self.ingestion,
            max_pages=1,
        )

        report = engine.research("What is a Python variable?")

        self.assertEqual(report.ingested_count, 1)
        self.assertGreater(len(report.analysis.claims), 0)
        self.assertGreater(len(report.verification_results), 0)

        verified = report.verification_results[0]
        self.assertEqual(
            verified.status,
            "INSUFFICIENT_EVIDENCE",
        )
        self.assertGreater(verified.run_id, 0)

        history = engine.verification_workflow.get_history(
            verified.claim_text
        )
        self.assertTrue(history)
        self.assertEqual(history[0]["id"], verified.run_id)


if __name__ == "__main__":
    unittest.main()
