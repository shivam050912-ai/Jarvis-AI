import unittest
from types import SimpleNamespace

from intelligence.research_engine import DeepResearchEngine
from tools.search.base import SearchConnector, SearchResult
from tools.search.manager import SearchManager
from tools.search.quality import SearchQuality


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

    def test_duplicate_urls_are_ingested_once(self):
        connector = FakeConnector([
            SearchResult(
                "Python guide",
                "https://example.com/python",
                "Python programming guide",
            )
        ])
        ingestion = FakeIngestion()
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=ingestion,
        )

        report = engine.research("What is Python?")

        self.assertEqual(len(ingestion.urls), 1)
        self.assertEqual(report.ingested_count, 1)
        self.assertEqual(report.pages_attempted, 1)
        self.assertEqual(report.searched_count, 1)

    def test_page_failure_does_not_stop_other_pages(self):
        connector = FakeConnector([
            SearchResult(
                "Python failed page",
                "https://example.com/fail",
                "Python programming guide",
            ),
            SearchResult(
                "Python good page",
                "https://example.org/good",
                "Python programming tutorial",
            ),
        ])
        ingestion = FakeIngestion({
            "https://example.com/fail"
        })
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=ingestion,
        )

        report = engine.research("What is Python?")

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
                "Python programming guide",
            )
        ], name="working_provider")
        engine = DeepResearchEngine(
            search_manager=self.make_manager([failed, working]),
            ingestion=FakeIngestion(),
        )

        report = engine.research("What is Python?")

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
                "Python programming guide",
            )
            for number in range(5)
        ])
        ingestion = FakeIngestion()
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=ingestion,
            max_pages=2,
        )

        report = engine.research("What is Python?")

        self.assertEqual(report.searched_count, 2)
        self.assertEqual(len(ingestion.urls), 2)

    def test_default_manager_registers_three_providers(self):
        engine = DeepResearchEngine(
            ingestion=FakeIngestion()
        )
        names = {
            connector.name
            for connector in engine.search_manager.connectors
        }
        self.assertEqual(
            names,
            {"duckduckgo_lite", "bing", "wikipedia"},
        )

    def test_search_results_and_page_attempts_are_distinct(self):
        connector = FakeConnector([
            SearchResult(
                "Python guide",
                "https://example.com/python",
                "Python programming guide",
            ),
            SearchResult(
                "Python guide duplicate",
                "https://example.com/python/",
                "Python programming guide",
            ),
        ])
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=FakeIngestion(),
        )

        report = engine.research("What is Python?")

        self.assertEqual(report.queries_attempted, 1)
        # SearchManager deduplicates URLs before returning results.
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
                "Python programming guide",
            )
        ])
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=FakeIngestion(),
            analyzer=analyzer,
            verification_workflow=workflow,
        )

        report = engine.research("What is Python?")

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
                "Python programming guide",
            )
        ])
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=FakeIngestion(),
            analyzer=analyzer,
            verification_workflow=FakeWorkflow(),
            synthesizer=synthesizer,
        )

        report = engine.research("What is Python?")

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
                "Python programming guide",
            )
        ])
        engine = DeepResearchEngine(
            search_manager=self.make_manager([connector]),
            ingestion=FakeIngestion(),
            analyzer=analyzer,
            verification_workflow=FailingWorkflow(),
        )

        report = engine.research("What is Python?")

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


if __name__ == "__main__":
    unittest.main()
