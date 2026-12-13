from dataclasses import dataclass, field
from types import SimpleNamespace

from intelligence.ingestion import DocumentIngestion
from intelligence.research_planner import ResearchPlanner
from intelligence.research_analysis import ResearchAnalyzer
from intelligence.research_synthesis import ResearchSynthesizer
from intelligence.verification_workflow import VerificationWorkflow
from tools.search import (
    BingConnector,
    DuckDuckGoLiteConnector,
    SearchManager,
    WikipediaConnector,
)


@dataclass(frozen=True)
class ResearchSourceResult:
    query: str
    title: str
    url: str
    provider: str
    ingestion_result: object = None
    error: str = ""


@dataclass(frozen=True)
class ResearchVerification:
    claim_text: str
    status: str = ""
    rationale: str = ""
    run_id: int = None
    evidence_count: int = 0
    error: str = ""


@dataclass(frozen=True)
class ResearchReport:
    plan: object
    sources: tuple = field(default_factory=tuple)
    search_errors: tuple = field(default_factory=tuple)
    rejected_results: tuple = field(default_factory=tuple)
    queries_attempted: int = 0
    search_result_count: int = 0
    analysis: object = None
    verification_results: tuple = field(default_factory=tuple)
    synthesis: object = None

    @property
    def pages_attempted(self):
        return len(self.sources)

    @property
    def ingested_count(self):
        return sum(
            item.ingestion_result is not None
            for item in self.sources
        )

    @property
    def failed_count(self):
        return sum(bool(item.error) for item in self.sources)

    @property
    def searched_count(self):
        return len(self.sources)


class DeepResearchEngine:
    def __init__(
        self,
        planner=None,
        search_manager=None,
        ingestion=None,
        max_pages=8,
        analyzer=None,
        verification_workflow=None,
        synthesizer=None,
    ):
        if (
            not isinstance(max_pages, int)
            or isinstance(max_pages, bool)
            or max_pages < 1
        ):
            raise ValueError("max_pages must be a positive integer")

        self.planner = (
            planner if planner is not None
            else ResearchPlanner()
        )
        self.search_manager = (
            search_manager if search_manager is not None
            else self._build_search_manager()
        )
        self.ingestion = (
            ingestion if ingestion is not None
            else DocumentIngestion()
        )
        self.max_pages = max_pages
        self.analyzer = (
            analyzer if analyzer is not None
            else ResearchAnalyzer()
        )
        self.verification_workflow = verification_workflow
        self.synthesizer = (
            synthesizer if synthesizer is not None
            else ResearchSynthesizer()
        )

    @staticmethod
    def _build_search_manager():
        manager = SearchManager()

        manager.register(DuckDuckGoLiteConnector())
        manager.register(BingConnector())
        manager.register(WikipediaConnector())

        return manager

    def research(self, query):
        plan = self.planner.plan(query)
        sources = []
        search_errors = []
        rejected_results = []
        seen_urls = set()
        queries_attempted = 0
        search_result_count = 0

        for research_query in plan.questions:
            if len(sources) >= self.max_pages:
                break

            queries_attempted += 1

            try:
                report = self.search_manager.search(research_query)
            except Exception as error:
                search_errors.append({
                    "query": research_query,
                    "source": "search_manager",
                    "error": str(error),
                })
                continue

            search_result_count += len(report.results)

            for error in report.errors:
                search_errors.append({
                    "query": research_query,
                    **error,
                })

            for rejected in report.rejected:
                rejected_results.append({
                    "query": research_query,
                    **rejected,
                })

            for result in report.results:
                if len(sources) >= self.max_pages:
                    break

                normalized_url = (
                    self.search_manager.quality.normalize_url(
                        result.url
                    )
                )

                if not normalized_url or normalized_url in seen_urls:
                    continue

                seen_urls.add(normalized_url)

                try:
                    ingestion_result = self.ingestion.ingest_url(
                        result.url
                    )
                    sources.append(
                        ResearchSourceResult(
                            query=research_query,
                            title=result.title,
                            url=result.url,
                            provider=result.source,
                            ingestion_result=ingestion_result,
                        )
                    )
                except Exception as error:
                    sources.append(
                        ResearchSourceResult(
                            query=research_query,
                            title=result.title,
                            url=result.url,
                            provider=result.source,
                            error=str(error),
                        )
                    )

        source_results = tuple(sources)
        analysis = self.analyzer.analyze(
            SimpleNamespace(sources=source_results)
        )

        verification_results = []
        claim_store = getattr(
            self.ingestion, "claim_store", None
        )
        workflow = self.verification_workflow

        if workflow is None and claim_store is not None:
            workflow = VerificationWorkflow(
                claim_store=claim_store
            )
            self.verification_workflow = workflow

        if workflow is not None:
            for claim in getattr(analysis, "claims", ()):
                try:
                    result = workflow.verify(
                        claim.text,
                        search_complete=False,
                    )
                    verification_results.append(
                        ResearchVerification(
                            claim_text=claim.text,
                            status=result.verification.status,
                            rationale=result.verification.rationale,
                            run_id=result.run_id,
                            evidence_count=(
                                result.verification.evidence_count
                            ),
                        )
                    )
                except Exception as error:
                    verification_results.append(
                        ResearchVerification(
                            claim_text=claim.text,
                            error=str(error),
                        )
                    )

        verification_results = tuple(verification_results)
        synthesis_input = SimpleNamespace(
            plan=plan,
            sources=source_results,
            search_errors=tuple(search_errors),
            rejected_results=tuple(rejected_results),
            analysis=analysis,
            verification_results=verification_results,
        )
        synthesis = self.synthesizer.synthesize(
            synthesis_input
        )

        return ResearchReport(
            plan=plan,
            sources=source_results,
            search_errors=tuple(search_errors),
            rejected_results=tuple(rejected_results),
            queries_attempted=queries_attempted,
            search_result_count=search_result_count,
            analysis=analysis,
            verification_results=verification_results,
            synthesis=synthesis,
        )
