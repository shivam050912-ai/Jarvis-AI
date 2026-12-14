import unittest
from types import SimpleNamespace

from intelligence.research_engine import DeepResearchEngine
from tools.search.base import SearchConnector, SearchResult
from tools.search.manager import SearchManager
from tools.search.quality import SearchQuality
from tools.search.extractor import ExtractionResult


class FakeConnector(SearchConnector):
    name = "fake"

    def __init__(self, results=None, error=None, name="fake"):
        self.name = name
        self.results = results or []
        self.error = error
        self.queries = []

    def search(self, query):
        self.queries.append(query)
        if self.error:
            raise RuntimeError(self.error)
        return self.results


class FakeIngestion:
    def __init__(self, failures=None):
        self.urls = []
        self.failures = failures or set()

    def ingest_url(self, url):
        self.urls.append(url)
        if url in self.failures:
            raise RuntimeError("page extraction failed")
        return SimpleNamespace(document_id=len(self.urls))


class DeepResearchEngineTests(unittest.TestCase):
    def make_manager(self, connectors):
        manager = SearchManager(
            quality=SearchQuality(min_score=0)
        )
        for connector in connectors:
            manager.register(connector)
        return manager

    def test_search_mode_preserves_google_operators_and_returns_ranked_results(self):
        query = "site:gov.in climate change after:2024-01-01"
        connector = FakeConnector([
            SearchResult(
                "Climate change government report",
                "https://example.gov.in/climate",
                "Climate change research, impacts and adaptation report.",
            )
        ])
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=FakeIngestion(),
        )

        page = engine.search(query, max_results=5)

        self.assertEqual(connector.queries, [query])
        self.assertEqual(page.queries_attempted, 1)
        self.assertEqual(page.search_result_count, 1)
        self.assertEqual(len(page.results), 1)
        self.assertGreater(page.results[0].relevance_score, 0)

    def test_search_mode_collapses_syndicated_content_across_hosts(self):
        connector = FakeConnector([
            SearchResult(
                "Climate change report and latest findings",
                "https://publisher-one.example/climate",
                "Climate change affects temperature, rainfall, oceans, ecosystems, agriculture and public health across many regions.",
            ),
            SearchResult(
                "Climate change report and latest findings",
                "https://publisher-two.example/copy",
                "Climate change affects temperature, rainfall, oceans, ecosystems, agriculture and public health across many regions.",
            ),
        ])
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=FakeIngestion(),
        )

        page = engine.search("climate change")

        self.assertEqual(len(page.results), 1)
        self.assertTrue(any(
            item.get("reason") == "near_duplicate_content"
            for item in page.rejected_results
        ))

    def test_refresh_stale_documents_reindexes_matching_public_pages(self):
        class Store:
            def find_stale_documents(self, max_age_days=30, limit=10):
                return [{
                    "id": 1,
                    "title": "Photosynthesis overview",
                    "source_url": "https://example.com/photosynthesis",
                    "canonical_url": "https://example.com/photosynthesis",
                    "etag": '"old"',
                    "http_last_modified": "",
                }]

        class Extractor:
            def extract(self, url, same_host=False, conditional_headers=None):
                self.last_call = (url, same_host, conditional_headers)
                return ExtractionResult(
                    url=url, title="Photosynthesis overview", description="",
                    text="Photosynthesis converts light energy into chemical energy.",
                    content_type="text/html", canonical_url=url, blocks=(),
                )

        class Ingestion:
            def __init__(self):
                self.store = Store()
                self.extractor = Extractor()
                self.saved = []

            def ingest_extraction(self, extraction):
                self.saved.append(extraction.url)
                return SimpleNamespace(document_id=1)

        ingestion = Ingestion()
        engine = DeepResearchEngine(
            search_manager=self.make_manager([]), ingestion=ingestion,
        )

        report = engine.refresh_stale_documents(max_age_days=30, limit=10)

        self.assertEqual(report.requested, 1)
        self.assertEqual(report.refreshed, 1)
        self.assertEqual(ingestion.saved, ["https://example.com/photosynthesis"])
        self.assertEqual(ingestion.extractor.last_call, (
            "https://example.com/photosynthesis", True,
            {"If-None-Match": '"old"'},
        ))

    def test_refresh_refuses_cross_host_redirect_and_preserves_old_index(self):
        class Store:
            def find_stale_documents(self, max_age_days=30, limit=10):
                return [{
                    "id": 1,
                    "title": "Photosynthesis overview",
                    "source_url": "https://example.com/photosynthesis",
                    "canonical_url": "https://example.com/photosynthesis",
                    "etag": "",
                    "http_last_modified": "",
                }]

        class Extractor:
            def extract(self, url, same_host=False, conditional_headers=None):
                return ExtractionResult(
                    url="https://other.example/moved", title="Photosynthesis overview",
                    description="", text="Photosynthesis converts light energy into chemical energy.",
                    content_type="text/html", canonical_url="https://other.example/moved",
                    blocks=(),
                )

        class Ingestion:
            def __init__(self):
                self.store = Store()
                self.extractor = Extractor()
                self.saved = []

            def ingest_extraction(self, extraction):
                self.saved.append(extraction.url)

        ingestion = Ingestion()
        engine = DeepResearchEngine(
            search_manager=self.make_manager([]), ingestion=ingestion,
        )
        report = engine.refresh_stale_documents()
        self.assertEqual(report.refreshed, 0)
        self.assertEqual(ingestion.saved, [])
        self.assertTrue(report.errors)

    def test_searches_all_planned_questions(self):
        connector = FakeConnector([
            SearchResult(
                "Python Java comparison",
                "https://example.com/compare",
                "Python Java comparison guide",
            )
        ])
        manager = self.make_manager([connector])
        engine = DeepResearchEngine(
            search_manager=manager,
            ingestion=FakeIngestion(),
        )

        report = engine.research("Compare Python and Java")

        self.assertEqual(len(connector.queries), 4)
        self.assertEqual(report.plan.strategy, "comparison")
        self.assertEqual(report.queries_attempted, 4)
        self.assertEqual(report.search_result_count, 4)


    def test_search_snippet_is_preserved_as_page_description_evidence(self):
        class FakeExtractor:
            def extract(self, url):
                return ExtractionResult(
                    url=url, title="Photosynthesis", description="",
                    text="The fetched page body is incomplete.",
                    content_type="text/html", canonical_url=url, blocks=(),
                )

        class CheckedIngestion:
            extractor = FakeExtractor()

        engine = DeepResearchEngine(
            search_manager=self.make_manager([]), ingestion=CheckedIngestion()
        )
        result = SearchResult(
            "Photosynthesis", "https://example.com/photosynthesis",
            "Photosynthesis is the process by which plants convert light energy into chemical energy.",
        )
        _query, _result, extraction, error = engine._extract_one(
            ("photosynthesis", result)
        )
        self.assertIsNone(error)
        self.assertIn("Photosynthesis is the process", extraction.description)

    def test_simple_question_content_quality_uses_subject_not_search_modifiers(self):
        class TrackingQuality(SearchQuality):
            def __init__(self):
                super().__init__(min_score=0)
                self.queries = []

            def evaluate(self, query, result):
                self.queries.append(query)
                return super().evaluate(query, result)

        quality = TrackingQuality()
        manager = SearchManager(quality=quality)
        manager.register(FakeConnector([
            SearchResult(
                "Photosynthesis",
                "https://example.com/photosynthesis",
                "Photosynthesis is a process in green plants.",
            )
        ]))
        engine = DeepResearchEngine(
            search_manager=manager, ingestion=FakeIngestion()
        )
        engine.research("What is photosynthesis?")
        # A normal question now uses one focused query to reduce mobile latency.
        self.assertEqual(quality.queries.count("photosynthesis"), 1)

    def test_short_python_query_uses_single_fast_query(self):
        connector = FakeConnector([
            SearchResult(
                "Python programming language",
                "https://example.com/python",
                "Python is a programming language.",
            )
        ])
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=FakeIngestion(),
        )
        report = engine.research("What is Python?")
        self.assertFalse(report.clarification)
        self.assertTrue(connector.queries)
        self.assertEqual(report.queries_attempted, 1)

    def test_duplicate_urls_are_ingested_once(self):
        connector = FakeConnector([
            SearchResult(
                "Python guide",
                "https://example.com/python",
                "Python programming language guide",
            )
        ])
        ingestion = FakeIngestion()
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=ingestion,
        )

        report = engine.research("What is the Python programming language?")

        self.assertEqual(len(ingestion.urls), 1)
        self.assertEqual(report.ingested_count, 1)
        self.assertEqual(report.pages_attempted, 1)
        self.assertEqual(report.searched_count, 1)

    def test_irrelevant_extracted_page_is_not_stored(self):
        class FakeExtractor:
            def extract(self, url):
                return SimpleNamespace(
                    title="Combat terminology",
                    description="A downed opponent in a combat game.",
                    text="A downed opponent is a combatant on the ground.",
                )

        class CheckedIngestion:
            def __init__(self):
                self.extractor = FakeExtractor()
                self.stored = []

            def ingest_extraction(self, extraction):
                self.stored.append(extraction)
                return SimpleNamespace(document_id=len(self.stored))

        connector = FakeConnector([
            SearchResult(
                "Exponent explanation",
                "https://example.com/exponent",
                "Exponent is a mathematical concept.",
            )
        ])
        ingestion = CheckedIngestion()
        engine = DeepResearchEngine(
            search_manager=SearchManager(),
            ingestion=ingestion,
        )
        engine.search_manager.register(connector)

        report = engine.research("exponent")

        self.assertEqual(ingestion.stored, [])
        self.assertEqual(report.ingested_count, 0)
        self.assertTrue(any(
            item.get("reason") == "page_content_not_relevant"
            for item in report.rejected_results
        ))

    def test_page_failure_does_not_stop_other_pages(self):
        connector = FakeConnector([
            SearchResult(
                "Python failed page",
                "https://example.com/fail",
                "Python programming language guide",
            ),
            SearchResult(
                "Python good page",
                "https://example.org/good",
                "Python programming language tutorial",
            ),
        ])
        ingestion = FakeIngestion({
            "https://example.com/fail"
        })
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=ingestion,
        )

        report = engine.research("What is the Python programming language?")

        self.assertEqual(report.searched_count, 2)
        self.assertEqual(report.failed_count, 1)
        self.assertEqual(report.ingested_count, 1)

    def test_search_provider_failure_is_recorded(self):
        failed = FakeConnector(
            error="provider timeout",
            name="failed_provider",
        )
        working = FakeConnector([
            SearchResult(
                "Python guide",
                "https://example.com/python",
                "Python programming language guide",
            )
        ], name="working_provider")
        engine = DeepResearchEngine(
            search_manager=self.make_manager([failed, working]),
            ingestion=FakeIngestion(),
        )

        report = engine.research("What is the Python programming language?")

        self.assertEqual(len(report.search_errors), 1)
        self.assertIn(
            "provider timeout",
            report.search_errors[0]["error"],
        )
        self.assertEqual(report.ingested_count, 1)

    def test_page_limit_is_respected(self):
        connector = FakeConnector([
            SearchResult(
                f"Python guide {number}",
                f"https://example.com/page{number}",
                "Python programming language guide",
            )
            for number in range(5)
        ])
        ingestion = FakeIngestion()
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=ingestion,
            max_pages=2,
        )

        report = engine.research("What is the Python programming language?")

        self.assertEqual(report.searched_count, 2)
        self.assertEqual(len(ingestion.urls), 2)

    def test_company_query_is_not_subject_to_a_special_corporate_identity_filter(self):
        connector = FakeConnector([
            SearchResult(
                "Binary Fusion - Custom Software and App Development",
                "https://binary-fusion.com/",
                "Binary Fusion is a software development company offering custom software and mobile apps.",
            ),
            SearchResult(
                "Binary Fusion company profile",
                "https://www.linkedin.com/company/binary-fusion/",
                "Binary Fusion is a software development company.",
            ),
        ])
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=FakeIngestion(),
        )
        report = engine.research("what is binary fusion")
        self.assertFalse(report.clarification)
        self.assertGreater(report.ingested_count, 0)

    def test_default_manager_registers_google_and_supporting_providers(self):
        engine = DeepResearchEngine(
            ingestion=FakeIngestion()
        )
        names = {
            connector.name
            for connector in engine.search_manager.connectors
        }
        self.assertEqual(
            names,
            {"google", "duckduckgo_lite", "bing", "wikipedia", "crossref"},
        )

    def test_search_results_and_page_attempts_are_distinct(self):
        connector = FakeConnector([
            SearchResult(
                "Python guide",
                "https://example.com/python",
                "Python programming language guide",
            ),
            SearchResult(
                "Python guide duplicate",
                "https://example.com/python/",
                "Python programming language guide",
            ),
        ])
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=FakeIngestion(),
        )

        report = engine.research("What is the Python programming language?")

        self.assertEqual(report.queries_attempted, 1)
        # A normal question uses one focused query rather than four variants.
        self.assertEqual(report.search_result_count, 1)
        self.assertEqual(report.pages_attempted, 1)
        self.assertEqual(report.ingested_count, 1)

    def test_invalid_page_limit_is_rejected(self):
        for value in (0, -1, True, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DeepResearchEngine(
                        ingestion=FakeIngestion(),
                        max_pages=value,
                    )


    def test_research_verification_is_included_in_report(self):
        class FakeWorkflow:
            def __init__(self):
                self.calls = []

            def verify(self, claim_text, **kwargs):
                self.calls.append((claim_text, kwargs))
                verification = SimpleNamespace(
                    status="INSUFFICIENT_EVIDENCE",
                    rationale="Source independence is unknown.",
                    evidence_count=1,
                )
                return SimpleNamespace(
                    verification=verification,
                    run_id=7,
                )

        workflow = FakeWorkflow()
        analyzer = SimpleNamespace(
            analyze=lambda report: SimpleNamespace(
                claims=(SimpleNamespace(text="Python is popular"),)
            )
        )
        connector = FakeConnector([
            SearchResult(
                "Python guide",
                "https://example.com/python",
                "Python programming language guide",
            )
        ])
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=FakeIngestion(),
            analyzer=analyzer,
            verification_workflow=workflow,
        )

        report = engine.research("What is the Python programming language?")

        self.assertEqual(len(report.verification_results), 1)
        result = report.verification_results[0]
        self.assertEqual(result.status, "INSUFFICIENT_EVIDENCE")
        self.assertEqual(result.run_id, 7)
        self.assertEqual(result.evidence_count, 1)
        self.assertEqual(
            workflow.calls[0][0],
            "Python is popular",
        )
        self.assertFalse(
            workflow.calls[0][1]["search_complete"]
        )
        self.assertNotIn("source_groups", workflow.calls[0][1])

    def test_synthesis_is_attached_after_verification(self):
        class FakeWorkflow:
            def verify(self, claim_text, **kwargs):
                return SimpleNamespace(
                    verification=SimpleNamespace(
                        status="INSUFFICIENT_EVIDENCE",
                        rationale="Not enough independent evidence.",
                        evidence_count=1,
                    ),
                    run_id=9,
                )

        class FakeSynthesizer:
            def __init__(self):
                self.received = None

            def synthesize(self, report):
                self.received = report
                return SimpleNamespace(overview="Synthesis complete.")

        synthesizer = FakeSynthesizer()
        analyzer = SimpleNamespace(
            analyze=lambda report: SimpleNamespace(
                claims=(SimpleNamespace(text="Python is popular"),)
            )
        )
        connector = FakeConnector([
            SearchResult(
                "Python guide",
                "https://example.com/python",
                "Python programming language guide",
            )
        ])
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=FakeIngestion(),
            analyzer=analyzer,
            verification_workflow=FakeWorkflow(),
            synthesizer=synthesizer,
        )

        report = engine.research("What is the Python programming language?")

        self.assertEqual(
            report.synthesis.overview,
            "Synthesis complete.",
        )
        self.assertEqual(
            len(synthesizer.received.verification_results),
            1,
        )
        self.assertEqual(
            synthesizer.received.verification_results[0].status,
            "INSUFFICIENT_EVIDENCE",
        )

    def test_verification_failure_does_not_stop_research(self):
        class FailingWorkflow:
            def verify(self, claim_text, **kwargs):
                raise RuntimeError("verification storage failed")

        analyzer = SimpleNamespace(
            analyze=lambda report: SimpleNamespace(
                claims=(SimpleNamespace(text="Python is popular"),)
            )
        )
        connector = FakeConnector([
            SearchResult(
                "Python guide",
                "https://example.com/python",
                "Python programming language guide",
            )
        ])
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=FakeIngestion(),
            analyzer=analyzer,
            verification_workflow=FailingWorkflow(),
        )

        report = engine.research("What is the Python programming language?")

        self.assertEqual(report.ingested_count, 1)
        self.assertEqual(len(report.verification_results), 1)
        self.assertIn(
            "verification storage failed",
            report.verification_results[0].error,
        )
        self.assertEqual(
            report.verification_results[0].status,
            "",
        )

    def test_refresh_uses_http_304_without_reingesting_unchanged_page(self):
        class Store:
            def __init__(self):
                self.checked = []
            def find_stale_documents(self, max_age_days=30, limit=10):
                return [{
                    "id": 7,
                    "title": "Photosynthesis overview",
                    "source_url": "https://example.com/photosynthesis",
                    "canonical_url": "https://example.com/photosynthesis",
                    "etag": '"v3"',
                    "http_last_modified": "Wed, 10 Dec 2025 10:00:00 GMT",
                }]
            def mark_document_checked(self, document_id, fetched_at, etag="", http_last_modified=""):
                self.checked.append((document_id, fetched_at, etag, http_last_modified))

        class Extractor:
            def __init__(self):
                self.call = None
            def extract(self, url, same_host=False, conditional_headers=None):
                self.call = (url, same_host, conditional_headers)
                return SimpleNamespace(
                    not_modified=True,
                    fetched_at="2026-12-14T10:00:00+00:00",
                    etag='"v3"',
                    http_last_modified="Wed, 10 Dec 2025 10:00:00 GMT",
                )

        class Ingestion:
            def __init__(self):
                self.store = Store()
                self.extractor = Extractor()
                self.saved = []
            def ingest_extraction(self, extraction):
                self.saved.append(extraction)

        ingestion = Ingestion()
        engine = DeepResearchEngine(
            search_manager=self.make_manager([]), ingestion=ingestion,
        )
        report = engine.refresh_stale_documents()
        self.assertEqual(report.refreshed, 0)
        self.assertEqual(report.unchanged_or_skipped, 1)
        self.assertEqual(ingestion.saved, [])
        self.assertEqual(ingestion.store.checked[0][0], 7)
        self.assertEqual(ingestion.extractor.call[2], {
            "If-None-Match": '"v3"',
            "If-Modified-Since": "Wed, 10 Dec 2025 10:00:00 GMT",
        })


if __name__ == "__main__":
    unittest.main()
