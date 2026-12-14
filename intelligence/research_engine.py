from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from dataclasses import dataclass, field, replace
from types import SimpleNamespace
import re

from intelligence.ingestion import DocumentIngestion
from intelligence.crawler import WebCrawler
from intelligence.research_planner import ResearchPlanner
from intelligence.research_intelligence import ResearchQueryIntelligence
from intelligence.source_quality import SourceQualityEvaluator
from intelligence.research_analysis import ResearchAnalyzer
from intelligence.research_synthesis import ResearchSynthesizer
from intelligence.verification_workflow import VerificationWorkflow
from tools.search import (
    BingConnector,
    GoogleConnector,
    DuckDuckGoLiteConnector,
    SearchManager,
    WikipediaConnector,
    CrossrefConnector,
)


@dataclass(frozen=True)
class SearchResultsPage:
    query: str
    results: tuple = field(default_factory=tuple)
    errors: tuple = field(default_factory=tuple)
    rejected_results: tuple = field(default_factory=tuple)
    queries_attempted: int = 0
    search_result_count: int = 0


@dataclass(frozen=True)
class ResearchSourceResult:
    query: str
    title: str
    url: str
    provider: str
    ingestion_result: object = None
    error: str = ""


@dataclass(frozen=True)
class IndexRefreshReport:
    requested: int = 0
    refreshed: int = 0
    unchanged_or_skipped: int = 0
    errors: tuple = field(default_factory=tuple)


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
    clarification: str = ""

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
        max_pages=6,
        analyzer=None,
        verification_workflow=None,
        synthesizer=None,
        query_intelligence=None,
        max_crawl_pages=2,
        crawler=None,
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
        self.query_intelligence = (
            query_intelligence if query_intelligence is not None
            else ResearchQueryIntelligence()
        )
        self.source_quality = SourceQualityEvaluator()
        if not isinstance(max_crawl_pages, int) or isinstance(max_crawl_pages, bool) or max_crawl_pages < 0:
            raise ValueError("max_crawl_pages must be a non-negative integer")
        self.max_crawl_pages = max_crawl_pages
        if crawler is not None and not callable(getattr(crawler, "crawl_from_extractions", None)):
            raise TypeError("crawler must provide crawl_from_extractions")
        self.crawler = crawler

    @staticmethod
    def _build_search_manager():
        manager = SearchManager()

        # Google is the primary discovery provider. Two Google results are
        # scheduled for each supporting-provider result by SearchManager.
        manager.register(GoogleConnector(timeout=8, max_results=5))
        manager.register(BingConnector(timeout=7))
        manager.register(DuckDuckGoLiteConnector(timeout=7))
        manager.register(WikipediaConnector())
        # Crossref adds scholarly discovery without requiring an API key.
        # Its metadata is cached locally; abstracts are deliberately excluded.
        manager.register(CrossrefConnector(timeout=10, max_results=5))

        return manager

    def _search_one(self, query):
        try:
            return query, self.search_manager.search(query), None
        except Exception as error:
            return query, None, str(error)

    def _extract_one(self, item):
        query, result = item
        try:
            extraction = self.ingestion.extractor.extract(result.url)
            # Search snippets can contain a useful direct definition even when
            # a page's HTML body is incomplete or its lead is rendered oddly.
            # Preserve them as descriptive evidence; the information extractor
            # still has to classify the text as a real definition before it can
            # be used as an answer.
            snippet = getattr(result, "snippet", "")
            current_description = getattr(extraction, "description", "")
            if isinstance(snippet, str) and snippet.strip():
                merged_description = " ".join(
                    value.strip() for value in (current_description, snippet)
                    if isinstance(value, str) and value.strip()
                )
                if merged_description != current_description:
                    try:
                        extraction = replace(
                            extraction, description=merged_description
                        )
                    except TypeError:
                        pass
            return query, result, extraction, None
        except Exception as error:
            return query, result, None, str(error)

    def search(self, query, max_results=10, per_host=2):
        """Return a ranked SERP using bounded query fan-out and provider consensus.

        Search mode only discovers and ranks result links. It does not crawl or
        write pages to the local research index; deep research does that later.
        """
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Search query cannot be empty")
        if not isinstance(max_results, int) or isinstance(max_results, bool) or max_results < 1:
            raise ValueError("max_results must be a positive integer")
        if not isinstance(per_host, int) or isinstance(per_host, bool) or per_host < 1:
            raise ValueError("per_host must be a positive integer")

        profile = self.query_intelligence.analyze(query)
        if profile.is_greeting or profile.is_gibberish or profile.requires_clarification:
            return SearchResultsPage(
                query=profile.topic or profile.original,
                errors=(), rejected_results=(),
            )

        target = profile.topic or profile.original
        queries = profile.search_queries or (target,)
        # Two search variants at a time avoids multiplying all provider
        # connections without bound on mobile data and battery.
        with ThreadPoolExecutor(max_workers=min(2, len(queries))) as executor:
            reports = list(executor.map(self._search_one, queries))

        errors = []
        rejected = []
        by_url = {}
        raw_count = 0
        for search_query, report, error in reports:
            if error is not None:
                errors.append({"source": "search_manager", "query": search_query, "error": error})
                continue
            raw_count += len(report.results)
            errors.extend({"query": search_query, **item} for item in report.errors)
            rejected.extend({"query": search_query, **item} for item in report.rejected)
            for result in report.results:
                evaluation = self.search_manager.quality.evaluate(target, result)
                normalized_url = evaluation.get("normalized_url")
                if not evaluation.get("relevant") or not normalized_url:
                    rejected.append({
                        "query": search_query,
                        "source": result.source,
                        "title": result.title,
                        "reason": "below_relevance_threshold_after_query_normalization",
                        "quality": evaluation,
                    })
                    continue

                try:
                    source_profile = self.source_quality.evaluate(
                        result.url, title=result.title, description=result.snippet,
                    )
                except (TypeError, ValueError):
                    source_profile = None
                candidate = replace(
                    result,
                    relevance_score=float(evaluation["relevance"]),
                    source_type=(source_profile.source_type if source_profile else ""),
                    source_signals=(source_profile.signals if source_profile else ()),
                    metadata_completeness=(source_profile.metadata_completeness if source_profile else 0.0),
                )
                previous = by_url.get(normalized_url)
                if previous is None or (
                    candidate.relevance_score, candidate.metadata_completeness
                ) > (
                    previous.relevance_score, previous.metadata_completeness
                ):
                    by_url[normalized_url] = candidate

        ranked = sorted(
            by_url.values(),
            key=lambda item: (
                -item.relevance_score,
                -item.metadata_completeness,
                item.source.casefold(),
                item.title.casefold(),
            ),
        )
        ranked = self._collapse_near_duplicates(ranked, rejected)
        # Host diversity is applied after relevance ranking and backfilled only
        # when there are not enough distinct hosts to fill the requested page.
        selected = []
        deferred = []
        host_counts = {}
        for item in ranked:
            host = (urlsplit(item.url).hostname or "").casefold()
            if host_counts.get(host, 0) >= per_host:
                deferred.append(item)
                continue
            selected.append(item)
            host_counts[host] = host_counts.get(host, 0) + 1
            if len(selected) >= max_results:
                break
        if len(selected) < max_results:
            selected.extend(deferred[:max_results - len(selected)])

        return SearchResultsPage(
            query=target,
            results=tuple(selected[:max_results]),
            errors=tuple(errors),
            rejected_results=tuple(rejected),
            queries_attempted=len(queries),
            search_result_count=raw_count,
        )

    def _collapse_near_duplicates(self, results, rejected=None):
        unique = []
        for candidate in results:
            duplicate_of = next((
                existing for existing in unique
                if self.search_manager.quality.are_near_duplicates(
                    existing, candidate
                )
            ), None)
            if duplicate_of is None:
                unique.append(candidate)
            elif rejected is not None:
                rejected.append({
                    "source": candidate.source,
                    "title": candidate.title,
                    "url": candidate.url,
                    "reason": "near_duplicate_content",
                    "retained_url": duplicate_of.url,
                })
        return unique

    def refresh_stale_documents(self, max_age_days=30, limit=10):
        """Refresh public pages already in the local search index.

        This updates only the research-document index; it never reads, exports,
        or sends Stack Memory / user-taught knowledge to a provider.
        """
        store = getattr(self.ingestion, "store", None)
        extractor = getattr(self.ingestion, "extractor", None)
        if not callable(getattr(store, "find_stale_documents", None)):
            raise RuntimeError("The configured ingestion store cannot list stale documents")
        if not callable(getattr(extractor, "extract", None)):
            raise RuntimeError("The configured ingestion pipeline cannot refresh webpages")
        stale = store.find_stale_documents(
            max_age_days=max_age_days, limit=limit
        )
        errors = []
        refreshed = 0
        skipped = 0
        for item in stale:
            url = item.get("source_url", "")
            try:
                validators = {}
                if item.get("etag"):
                    validators["If-None-Match"] = item["etag"]
                if item.get("http_last_modified"):
                    validators["If-Modified-Since"] = item["http_last_modified"]
                extraction = extractor.extract(
                    url, same_host=True,
                    conditional_headers=validators or None,
                )
                if getattr(extraction, "not_modified", False):
                    marker = getattr(store, "mark_document_checked", None)
                    if not callable(marker):
                        raise RuntimeError("The configured store cannot record an unchanged-page check")
                    marker(
                        item["id"],
                        getattr(extraction, "fetched_at", ""),
                        getattr(extraction, "etag", ""),
                        getattr(extraction, "http_last_modified", ""),
                    )
                    skipped += 1
                    continue
                old_host = (urlsplit(item.get("canonical_url", url)).hostname or "").casefold()
                new_host = (urlsplit(getattr(extraction, "url", "")).hostname or "").casefold()
                if not old_host or old_host != new_host:
                    raise ValueError("Refresh redirect left the indexed publisher host")
                quality = self.search_manager.quality.evaluate_text(
                    item.get("title", ""),
                    getattr(extraction, "title", ""),
                    getattr(extraction, "description", ""),
                    getattr(extraction, "text", "")[:16000],
                    require_body_evidence=True,
                )
                if not quality.get("relevant"):
                    skipped += 1
                    errors.append({
                        "url": url,
                        "error": "Refreshed page no longer matches its indexed title; previous indexed copy was preserved.",
                    })
                    continue
                self.ingestion.ingest_extraction(extraction)
                refreshed += 1
            except Exception as error:
                errors.append({"url": url, "error": str(error)})
        return IndexRefreshReport(
            requested=len(stale), refreshed=refreshed,
            unchanged_or_skipped=skipped, errors=tuple(errors),
        )

    def research(self, query):
        profile = self.query_intelligence.analyze(query)
        plan = self.planner.plan(query)
        # Search expansions such as "definition" and "biography" are retrieval
        # hints, not required words in the fetched page body. Validate simple
        # question variants against the normalized subject instead.
        content_query = (
            profile.topic
            if plan.strategy == "single_question" and profile.topic
            else query
        )
        if profile.is_greeting or profile.is_gibberish or profile.requires_clarification:
            return ResearchReport(
                plan=replace(plan, questions=()),
                clarification=profile.clarification,
            )
        # Normal questions use one focused search request. Query fan-out is
        # reserved for explicit comparisons and deep research, where the extra
        # network round-trips materially improve coverage.
        if plan.strategy == "single_question":
            plan = replace(plan, questions=(query.strip(),))
        search_errors = []
        rejected_results = []
        candidate_items = []
        search_result_count = 0

        # Query fan-out runs concurrently. Each SearchManager already fans out
        # to its configured providers, so cap this layer to avoid a request
        # storm on mobile networks.
        questions = tuple(plan.questions)
        if questions:
            with ThreadPoolExecutor(
                max_workers=min(5, len(questions))
            ) as executor:
                search_reports = list(executor.map(
                    self._search_one, questions
                ))
        else:
            search_reports = []

        for research_query, report, error in search_reports:
            if error is not None:
                search_errors.append({
                    "query": research_query,
                    "source": "search_manager",
                    "error": error,
                })
                continue

            search_result_count += len(report.results)
            for item in report.errors:
                search_errors.append({
                    "query": research_query,
                    **item,
                })
            for item in report.rejected:
                rejected_results.append({
                    "query": research_query,
                    **item,
                })
            for result in report.results:
                candidate_items.append((content_query, result))

        # Keep the strongest result for each URL across all planned queries.
        # Search providers have already applied title/snippet relevance checks.
        by_url = {}
        for research_query, result in candidate_items:
            normalized_url = self.search_manager.quality.normalize_url(
                result.url
            )
            if not normalized_url:
                continue
            evaluation = self.search_manager.quality.evaluate(
                research_query, result
            )
            if not evaluation.get("relevant"):
                rejected_results.append({
                    "query": research_query,
                    "source": result.source,
                    "title": result.title,
                    "reason": "below_relevance_threshold",
                    "quality": evaluation,
                })
                continue
            previous = by_url.get(normalized_url)
            item = (research_query, result, evaluation["relevance"])
            if previous is None or item[2] > previous[2]:
                by_url[normalized_url] = item

        # search_result_count represents raw accepted search hits across all
        # planned query variants; page attempts are separately deduplicated.
        ordered_candidates = sorted(
            by_url.values(), key=lambda item: -item[2]
        )
        unique_ordered = []
        for candidate in ordered_candidates:
            result = candidate[1]
            duplicate = next((
                existing[1] for existing in unique_ordered
                if self.search_manager.quality.are_near_duplicates(
                    existing[1], result
                )
            ), None)
            if duplicate is None:
                unique_ordered.append(candidate)
            else:
                rejected_results.append({
                    "source": result.source, "title": result.title,
                    "url": result.url, "reason": "near_duplicate_content",
                    "retained_url": duplicate.url,
                })
        page_limit = min(self.max_pages, 3) if plan.strategy == "single_question" else self.max_pages
        ordered = unique_ordered[:page_limit]
        sources = []
        accepted_extractions = []

        has_preextract = (
            callable(getattr(getattr(self.ingestion, "extractor", None), "extract", None))
            and callable(getattr(self.ingestion, "ingest_extraction", None))
        )

        if has_preextract and ordered:
            # Download candidate pages concurrently, then write accepted
            # documents one-by-one to SQLite to avoid write-lock contention.
            extract_items = [(item[0], item[1]) for item in ordered]
            with ThreadPoolExecutor(
                max_workers=min(6, len(extract_items))
            ) as executor:
                extracted = list(executor.map(
                    self._extract_one, extract_items
                ))

            for research_query, result, extraction, error in extracted:
                if error is not None:
                    sources.append(ResearchSourceResult(
                        query=research_query,
                        title=result.title,
                        url=result.url,
                        provider=result.source,
                        error=error,
                    ))
                    continue

                page_quality = self.search_manager.quality.evaluate_text(
                    research_query,
                    extraction.title,
                    extraction.description,
                    extraction.text[:16000],
                    require_body_evidence=True,
                )
                if not page_quality["relevant"]:
                    rejected_results.append({
                        "query": research_query,
                        "source": result.source,
                        "title": extraction.title or result.title,
                        "reason": "page_content_not_relevant",
                        "quality": page_quality,
                    })
                    sources.append(ResearchSourceResult(
                        query=research_query,
                        title=extraction.title or result.title,
                        url=result.url,
                        provider=result.source,
                        error="Extracted page content did not sufficiently match the research query; it was not stored.",
                    ))
                    continue

                try:
                    ingestion_result = self.ingestion.ingest_extraction(
                        extraction
                    )
                    accepted_extractions.append(extraction)
                    sources.append(ResearchSourceResult(
                        query=research_query,
                        title=extraction.title or result.title,
                        url=result.url,
                        provider=result.source,
                        ingestion_result=ingestion_result,
                    ))
                except Exception as error:
                    sources.append(ResearchSourceResult(
                        query=research_query,
                        title=result.title,
                        url=result.url,
                        provider=result.source,
                        error=str(error),
                    ))
        else:
            # Lightweight injected test doubles and custom ingestors retain
            # their original interface.
            for research_query, result, _score in ordered:
                try:
                    ingestion_result = self.ingestion.ingest_url(
                        result.url
                    )
                    sources.append(ResearchSourceResult(
                        query=research_query,
                        title=result.title,
                        url=result.url,
                        provider=result.source,
                        ingestion_result=ingestion_result,
                    ))
                except Exception as error:
                    sources.append(ResearchSourceResult(
                        query=research_query,
                        title=result.title,
                        url=result.url,
                        provider=result.source,
                        error=str(error),
                    ))

        # Expand the search frontier by a very small, same-host crawl from
        # accepted seed pages. Robots policy is checked before each child fetch.
        if (
            plan.strategy != "single_question"
            and self.max_crawl_pages > 0 and accepted_extractions
            and callable(getattr(getattr(self.ingestion, "extractor", None), "extract", None))
            and callable(getattr(
                getattr(getattr(self.ingestion, "extractor", None), "transport", None),
                "fetch", None,
            ))
        ):
            try:
                if self.crawler is None:
                    self.crawler = WebCrawler(
                        self.ingestion.extractor,
                        max_pages=self.max_crawl_pages,
                        max_depth=2,
                    )
                crawl_report = self.crawler.crawl_from_extractions(
                    accepted_extractions, content_query,
                    max_pages=self.max_crawl_pages,
                )
                for item in crawl_report.errors:
                    search_errors.append({"source": "crawler", **item})
                rejected_results.extend(crawl_report.rejected)
                for extraction, _quality in crawl_report.pages:
                    try:
                        ingestion_result = self.ingestion.ingest_extraction(extraction)
                        sources.append(ResearchSourceResult(
                            query=content_query,
                            title=extraction.title or "Untitled document",
                            url=extraction.url,
                            provider="same-site crawler",
                            ingestion_result=ingestion_result,
                        ))
                    except Exception as error:
                        sources.append(ResearchSourceResult(
                            query=content_query,
                            title=getattr(extraction, "title", "Untitled document"),
                            url=getattr(extraction, "url", ""),
                            provider="same-site crawler",
                            error=str(error),
                        ))
            except Exception as error:
                search_errors.append({
                    "source": "crawler", "error": str(error),
                })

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

        clarification = ""

        return ResearchReport(
            plan=plan,
            sources=source_results,
            search_errors=tuple(search_errors),
            rejected_results=tuple(rejected_results),
            queries_attempted=len(questions),
            search_result_count=search_result_count,
            analysis=analysis,
            verification_results=verification_results,
            synthesis=synthesis,
            clarification=clarification,
        )
