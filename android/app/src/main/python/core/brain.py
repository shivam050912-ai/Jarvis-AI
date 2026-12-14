from core.decision import decide
from core.conversation import Conversation
from memory.stack import StackMemory
from intelligence.knowledge import KnowledgeBase
from intelligence.explainer import explain
from intelligence.learning import LearningSession
from memory.retrieval import OfflineRetriever
from intelligence.document_store import DocumentStore
from intelligence.rag import RAGEngine
from core.query_understanding import QueryUnderstandingEngine
from intelligence.ingestion import DocumentIngestion
from intelligence.research_engine import DeepResearchEngine
from intelligence.reasoning import ReasoningEngine
from intelligence.reasoning_models import ReasoningProblem
from intelligence.decision_engine import (
    DecisionEngine, DecisionAlternative, DecisionCriterion,
)
from intelligence.report_writer import ResearchReportWriter
from memory.wikipedia_memory import WikipediaMemory
from intelligence.answer_consensus import AnswerConsensus
from intelligence.answer_modes import parse_query_options, build_extractive_answer
from intelligence.calculator import calculate_query
from intelligence.research_intelligence import ResearchQueryIntelligence
from intelligence.spelling import SpellCorrector
from pathlib import Path
import re

class JARVISBrain:
    def __init__(self, db_path=None, research_engine=None, auto_research=True, report_dir=None, progress_callback=None, wikipedia_db_path=None):
        if db_path is None:
            self.memory = StackMemory()
            self.knowledge = KnowledgeBase()
            self.document_store = DocumentStore()
        else:
            self.memory = StackMemory(db_path)
            self.knowledge = KnowledgeBase(db_path)
            self.document_store = DocumentStore(db_path)

        self.conversation = Conversation()
        self.learning = LearningSession()
        self.retrieval = OfflineRetriever(
            self.memory, self.knowledge
        )
        self.rag = RAGEngine(
            self.memory, self.knowledge, self.document_store
        )
        self.wikipedia = WikipediaMemory(wikipedia_db_path)
        self.progress_callback = progress_callback
        self.last_topic = None
        self.query_engine = QueryUnderstandingEngine()
        self.spell_corrector = SpellCorrector()
        self.reasoning = ReasoningEngine()
        self.decision_engine = DecisionEngine()
        if not isinstance(auto_research, bool):
            raise TypeError("auto_research must be boolean")
        self.auto_research = auto_research
        self.research_engine = research_engine
        self.report_writer = ResearchReportWriter(report_dir)
        self.last_research_query = None
        self.last_research_report_text = None
        self.last_research_report = None
        self.last_answer_crosscheck = "not_checked"
        self.last_provisional_answer = None
        self.last_search_query = None
        self.last_search_results = ()
        self.pending_decision = None

    def _run_deep_research(self, query, concise=False, answer_mode="normal"):
        # Clear stale report state before starting a new research run.
        self.last_research_query = query
        self.last_research_report_text = None
        self.last_research_report = None
        self.last_answer_crosscheck = "not_checked"
        if self.research_engine is None:
            ingestion = DocumentIngestion(
                store=self.document_store
            )
            self.research_engine = DeepResearchEngine(
                ingestion=ingestion
            )

        if self.progress_callback:
            connectors = getattr(getattr(self.research_engine, "search_manager", None), "connectors", ())
            names = [getattr(item, "name", "search provider") for item in connectors]
            self.progress_callback("Searching the web... Providers: " + (", ".join(names) if names else "configured providers"))
        report = self.research_engine.research(query)
        self.last_research_report = report
        clarification = getattr(report, "clarification", "")
        if isinstance(clarification, str) and clarification.strip():
            self.last_research_query = query
            self.last_research_report_text = None
            return clarification
        lines = [
            f"Research plan: {report.plan.strategy}",
            f"Planned questions: {len(report.plan.questions)}",
            f"Queries attempted: {report.queries_attempted}",
            f"Search results returned: {report.search_result_count}",
            f"Pages processed: {report.pages_attempted}",
            f"Documents stored: {report.ingested_count}",
        ]

        dimensions = getattr(
            report.plan, "research_dimensions", ()
        )
        if isinstance(dimensions, (tuple, list)) and dimensions:
            lines.append("Research dimensions:")
            for dimension in dimensions:
                lines.append(f"- {dimension}")

        goals = getattr(report.plan, "coverage_goals", ())
        if isinstance(goals, (tuple, list)) and goals:
            lines.append("Coverage goals:")
            for goal in goals:
                lines.append(f"- {goal}")

        analysis = getattr(report, "analysis", None)
        candidate_count = getattr(
            analysis, "candidate_count", None
        )

        if isinstance(candidate_count, int):
            unique_count = analysis.unique_claim_count
            repeated = analysis.repeated_claims

            lines.extend([
                "",
                "Research findings overview:",
                f"Evidence candidates extracted: {candidate_count}",
                f"Unique exact claims: {unique_count}",
                f"Claims repeated across pages: {len(repeated)}",
            ])

            for claim in repeated[:3]:
                lines.append(
                    f"- {claim.text} "
                    f"(found on {claim.source_page_count} pages; "
                    f"source independence: "
                    f"{claim.source_independence})"
                )
                for url in claim.source_urls:
                    lines.append(f"  Source: {url}")

            contradictions = getattr(
                analysis, "contradictions", ()
            )
            if not isinstance(contradictions, (tuple, list)):
                contradictions = ()

            lines.append(
                f"Potential contradictions detected: "
                f"{len(contradictions)}"
            )

            for conflict in contradictions[:3]:
                lines.append(
                    f"- Potential conflict (not verified): "
                    f"{conflict.first_claim} VS "
                    f"{conflict.second_claim}"
                )
                lines.append(
                    f"  Rationale: {conflict.rationale}"
                )
                lines.append(
                    f"  Source independence: "
                    f"{conflict.source_independence}"
                )
                for url in conflict.first_source_urls:
                    lines.append(f"  First claim source: {url}")
                for url in conflict.second_source_urls:
                    lines.append(f"  Second claim source: {url}")

        synthesis = getattr(report, "synthesis", None)
        has_synthesis = (
            synthesis is not None
            and isinstance(
                getattr(synthesis, "overview", None), str
            )
            and isinstance(
                getattr(synthesis, "findings", None), tuple
            )
            and isinstance(
                getattr(synthesis, "conflicts", None), tuple
            )
            and isinstance(
                getattr(synthesis, "verification_counts", None),
                tuple,
            )
            and isinstance(
                getattr(synthesis, "limitations", None), tuple
            )
        )
        if has_synthesis:
            lines.extend([
                "",
                "Research synthesis:",
                synthesis.overview,
            ])

            evidence_findings = getattr(
                synthesis, "evidence_findings", ()
            )
            if evidence_findings:
                lines.append(
                    "Evidence-based findings "
                    "(extractive; not independently verified):"
                )
                for finding in evidence_findings[:5]:
                    kind = getattr(finding, "kind", "evidence")
                    term = getattr(finding, "term", "")
                    text = getattr(finding, "text", "")

                    if kind == "definition" and term:
                        lines.append(
                            f"- Definition — {term}: {text}"
                        )
                    else:
                        lines.append(f"- {kind}: {text}")

                    for section_title, heading_path in (
                        getattr(finding, "sections", ())[:2]
                    ):
                        path = " > ".join(heading_path)
                        section = section_title or path
                        if section and path and section != path:
                            section = f"{section} ({path})"
                        if section:
                            lines.append(f"  Section: {section}")

                    for url in getattr(
                        finding, "source_urls", ()
                    )[:2]:
                        lines.append(f"  Evidence source: {url}")

                    page_count = getattr(
                        finding, "source_page_count", 0
                    )
                    if page_count > 1:
                        lines.append(
                            f"  Appears on {page_count} distinct "
                            "page(s); independence not established."
                        )

                omitted = getattr(
                    synthesis, "omitted_evidence_count", 0
                )
                if omitted:
                    lines.append(
                        f"{omitted} additional evidence finding(s) "
                        "omitted from this display."
                    )

            if synthesis.findings:
                lines.append("Synthesized repeated findings:")
                for text, page_count, independence in synthesis.findings[:3]:
                    lines.append(
                        f"- {text} (pages: {page_count}; "
                        f"independence: {independence})"
                    )

            if synthesis.conflicts:
                lines.append("Synthesized potential conflicts:")
                for first, second, rationale, independence in synthesis.conflicts[:3]:
                    lines.append(
                        f"- Potential conflict (not verified): "
                        f"{first} VS {second}"
                    )
                    lines.append(f"  Rationale: {rationale}")
                    lines.append(
                        f"  Source independence: {independence}"
                    )

            if synthesis.verification_counts:
                lines.append("Verification status summary:")
                for status, count in synthesis.verification_counts:
                    lines.append(f"- {status}: {count}")

            if synthesis.limitations:
                lines.append("Research limitations:")
                for limitation in synthesis.limitations:
                    lines.append(f"- {limitation}")

        if report.sources:
            lines.append("\nSources:")
            seen_report_sources = set()
            for source in report.sources:
                source_key = (source.url or "").split("#", 1)[0].rstrip("/").casefold()
                if source_key and source_key in seen_report_sources:
                    continue
                if source_key:
                    seen_report_sources.add(source_key)
                if source.ingestion_result is not None:
                    extraction = source.ingestion_result.extraction
                    lines.append(
                        f"- {extraction.title or source.title} "
                        f"({source.url}) — stored as document "
                        f"{source.ingestion_result.document_id}"
                    )
                else:
                    lines.append(
                        f"- Failed: {source.title} ({source.url}) — "
                        f"{source.error}"
                    )

        if report.search_errors:
            lines.append(
                f"\nSearch provider errors: {len(report.search_errors)}"
            )

        if report.rejected_results:
            lines.append(
                f"Rejected search results: {len(report.rejected_results)}"
            )

        if not report.ingested_count:
            lines.append(
                "\nNo pages were successfully stored. "
                "The research did not produce usable stored documents."
            )
        else:
            lines.append(
                "\nStored research is available for local retrieval. "
                "Extracted evidence has not automatically been verified "
                "or promoted to trusted knowledge."
            )

        report_text = "\n".join(lines)
        self.last_research_query = query
        self.last_research_report_text = report_text
        if not concise:
            return report_text
        # Ordinary chat gets a compact, source-grounded extractive response.
        # Explicit `research ...` still receives the complete report.
        findings = getattr(synthesis, "evidence_findings", ()) if has_synthesis else ()
        if not findings:
            return "I couldn't find enough relevant evidence to provide a reliable answer."

        profile = ResearchQueryIntelligence().analyze(query)
        topic = profile.topic or query
        relationship_query = bool(re.match(
            r"^(?:capital|population|area|height|distance|number|price|cost|time)\b",
            topic, re.I,
        ))
        definition_request = bool(
            calculate_query(query) is None
            and profile.kind == "question"
            and not profile.freshness_sensitive
            and not relationship_query
            and re.match(
                r"^(?:what\s+(?:is|are|was|were)|who\s+(?:is|are|was|were))\b",
                query, re.I,
            )
            and 1 <= len(profile.terms) <= 3
        )

        definition_findings = [
            item for item in findings
            if getattr(item, "kind", "").casefold() == "definition"
            and ResearchQueryIntelligence.evidence_matches(
                query,
                getattr(item, "text", ""),
                " ".join(
                    part for section, path in getattr(item, "sections", ())
                    for part in (str(section), *map(str, path)) if part
                ),
            )
        ]

        # A direct "what is / who was" question needs a definition or an
        # identifying statement. A random sentence that merely mentions the
        # topic is not a valid substitute.
        if definition_request and not definition_findings:
            return (
                "I found topic-related material, but none of the retrieved "
                "passages provided a clear, directly relevant definition or "
                "identification. I will not present an incidental sentence "
                "as the answer."
            )

        if answer_mode != "normal":
            answer_findings = definition_findings if definition_request else [
                item for item in findings
                if ResearchQueryIntelligence.evidence_matches(
                    query, getattr(item, "text", ""),
                    " ".join(
                        part for section, path in getattr(item, "sections", ())
                        for part in (str(section), *map(str, path)) if part
                    ),
                )
            ]
            formatted = build_extractive_answer(
                [getattr(item, "text", "") for item in answer_findings],
                topic, answer_mode,
            )
            if formatted.word_count:
                source_lines = []
                seen_urls = set()
                for finding in answer_findings:
                    for url in getattr(finding, "source_urls", ()):
                        if url and url not in seen_urls:
                            seen_urls.add(url)
                            source_lines.append(f"- {url}")
                answer = (
                    "Online research summary (extractive):\n\n"
                    + formatted.text
                    + "\n\nSource material only; independent confirmation is not established."
                    + ("\n\nSources:\n" + "\n".join(source_lines[:6]) if source_lines else "")
                )
                return self._crosscheck_single_provider_answer(
                    query, answer, report, answer_mode, findings
                )
            return "I couldn't find enough relevant source text to prepare that answer reliably."

        if definition_findings:
            definition_findings.sort(
                key=lambda item: (
                    -len(getattr(item, "canonical_urls", ()) or getattr(item, "source_urls", ())),
                    not bool(getattr(item, "term", "")),
                    getattr(item, "text", "").casefold(),
                )
            )
            chosen = definition_findings[0]
            urls = tuple(dict.fromkeys(getattr(chosen, "source_urls", ())))
            domains = {
                (url.split("/", 3)[2].lower().removeprefix("www."))
                for url in urls if "://" in url
            }
            lines = ["Online research answer:", chosen.text, ""]
            if len(domains) >= 2:
                lines.append(
                    f"The matching definition was found across {len(domains)} source domains; editorial independence was not established."
                )
            else:
                lines.append(
                    "Source coverage: 1 source (not independently verified)."
                )
            if urls:
                lines.extend(["", "Sources:"])
                lines.extend(f"- {url}" for url in urls[:5])
            return self._crosscheck_single_provider_answer(
                query, "\n".join(lines), report, answer_mode, findings
            )

        decision = AnswerConsensus.decide(findings, query)
        if decision.winner is not None and decision.winner.votes >= 2:
            winner = decision.winner
            lines = [
                "Online research answer:",
                winner.text,
                "",
                f"Cross-site support: the same finding appeared on {winner.votes} website domain(s).",
                "Editorial independence was not independently established.",
            ]
            if winner.source_urls:
                lines.extend(["", "Sources:"])
                lines.extend(f"- {url}" for url in winner.source_urls[:5])
            return self._crosscheck_single_provider_answer(
                query, "\n".join(lines), report, answer_mode, findings
            )

        # A useful answer from one search provider is still displayed. It is
        # checked against local encyclopedia content in the background below;
        # lack of a second provider is not itself a reason to discard it.
        successful_providers = self._providers_for_findings(
            report, findings
        )
        if len(successful_providers) == 1:
            candidates = [
                item for item in findings
                if ResearchQueryIntelligence.evidence_matches(
                    query,
                    getattr(item, "text", ""),
                    " ".join(
                        part for section, path in getattr(item, "sections", ())
                        for part in (str(section), *map(str, path)) if part
                    ),
                )
            ]
            if candidates:
                candidates.sort(key=lambda item: (
                    getattr(item, "kind", "").casefold() != "definition",
                    -len(getattr(item, "text", "").split()),
                ))
                chosen = candidates[0]
                lines = ["Online research answer:", chosen.text]
                urls = tuple(dict.fromkeys(getattr(chosen, "source_urls", ())))
                if urls:
                    lines.extend(["", "Sources:"])
                    lines.extend(f"- {url}" for url in urls[:5])
                return self._crosscheck_single_provider_answer(
                    query, "\n".join(lines), report, answer_mode, findings
                )

        return "I couldn't find enough relevant evidence to provide a reliable answer."

    def _reasoning_response(self, query, promote_local=False):
        result = self.reasoning.reason_with_rag(
            ReasoningProblem(question=query),
            self.rag,
            promote_local=promote_local,
        )
        relevant_evidence = getattr(result, "relevant_evidence", ())
        if not isinstance(relevant_evidence, (tuple, list)) or not relevant_evidence:
            return None
        result_text = getattr(result, "text", "")
        if not isinstance(result_text, str):
            return None
        uncertainty = getattr(result, "uncertainty", "unknown")
        rationale = getattr(result, "rationale", "")
        lines = [
            "Reasoning conclusion:", result_text, "",
            f"Uncertainty: {uncertainty}", f"Rationale: {rationale}",
            "", "Relevant evidence:",
        ]
        for item in relevant_evidence:
            item_text = getattr(item, "text", "")
            if isinstance(item_text, str):
                lines.append(f"- {item_text}")
            source = getattr(item, "source", "")
            if isinstance(source, str) and source:
                lines.append(f"  Source: {source}")

        conflicts = getattr(result, "conflicts", ())
        if not isinstance(conflicts, (tuple, list)):
            conflicts = ()
        if conflicts:
            lines.extend(["", "Evidence conflicts:"])
            for conflict in conflicts:
                if isinstance(conflict, dict):
                    lines.append(
                        f"- {conflict.get('first', 'Claim')} VS "
                        f"{conflict.get('second', 'conflicting evidence')}"
                    )
                    lines.append(f"  Rationale: {conflict.get('rationale', '')}")
                else:
                    lines.append(
                        f"- {getattr(conflict, 'first_claim', '')} VS "
                        f"{getattr(conflict, 'second_claim', '')}"
                    )
        return "\n".join(lines)

    def _research_response(
        self, query, answer_mode="normal", include_stack=False
    ):
        context = self.rag.build_context(
            query, include_stack=include_stack
        )
        if not context["result_count"]:
            return None

        # Extract answers only from retrieved document body text. The context
        # string also contains source labels and metadata, which must never be
        # treated as factual content or displayed as an answer.
        passages = context.get("passages", ())
        # Keep passage text and title metadata in the same filtered sequence.
        # Mixing Stack/Knowledge titles into this list shifted document titles
        # onto the wrong passage and could contaminate topic checks.
        document_texts = []
        source_titles = []
        for item in passages:
            if not isinstance(item, dict) or item.get("source", "document") != "document":
                continue
            passage_text = item.get("text", "")
            if not isinstance(passage_text, str) or not passage_text.strip():
                continue
            heading_path = item.get("heading_path", ())
            if isinstance(heading_path, str):
                heading_path = (heading_path,) if heading_path else ()
            section_scope = (
                item.get("section_title")
                or " ".join(str(part) for part in heading_path)
            )
            document_texts.append(passage_text)
            source_titles.append(f"{item.get('title', '')} || {section_scope}")
        if not document_texts:
            return None
        formatted = build_extractive_answer(
            document_texts, query, answer_mode,
            source_titles=source_titles,
        )
        if not formatted.text or formatted.word_count == 0:
            return None
        if answer_mode != "normal" and not formatted.complete and self.auto_research:
            # Keep searching for more evidence rather than treating a short
            # stored extract as a completed :deep/:long response.
            return None

        sources = []
        seen_sources = set()
        for source in context["sources"]:
            if source["source"] == "document":
                identity = (
                    "document",
                    (source.get("canonical_url") or source.get("source_url")
                     or str(source.get("document_id", ""))).split("#", 1)[0].rstrip("/").casefold(),
                )
                line = (
                    "- Research document (not yet been independently verified): "
                    f"{source['title']} — {source['source_url']}"
                )
            else:
                # Extractive answer text above uses document passages only.
                # Knowledge/Stack entries did not contribute to that answer
                # and must not be presented as supporting citations.
                continue
            if identity not in seen_sources:
                seen_sources.add(identity)
                sources.append(line)

        first = context["sources"][0]
        self.last_topic = first.get("topic") or first.get("title") or self.last_topic
        return (
            "From stored research material (extractive):\n\n"
            + formatted.text
            + "\n\nSources:\n"
            + "\n".join(sources)
        )

    @staticmethod
    def _is_personal_query(query):
        normalized = " " + " ".join(query.lower().split()) + " "
        explicit = (
            " who am i ", " what is my ", " what are my ",
            " what do you remember about me ",
            " what do you know about me ", " tell me about myself ",
            " my personal ", " my project ", " my account ",
            " what do you remember about us ", " what did we discuss ",
            " what have we discussed ", " our project ",
            " our conversation ", " our plan ", " our plans ",
        )
        if any(phrase in normalized for phrase in explicit):
            return True
        # Generic uses of "we/our" occur in ordinary public questions
        # (e.g. "what will we 4+6" or "why do we need water"). They are
        # not enough to establish that a query seeks private user memory.
        return bool(re.search(r"\b(me|my|mine)\b", query, re.I))

    @staticmethod
    def _is_research_answer(value):
        if not isinstance(value, str) or not value.strip():
            return False
        normalized = value.strip().casefold()
        unreliable_prefixes = (
            "i couldn't find enough relevant evidence",
            "i couldn't find enough relevant source text",
            "i could not find enough relevant source text",
            "i found topic-related material, but none of the retrieved passages",
            "automatic research could not complete",
            "automatic online research could not complete",
            "research could not be completed",
            "no pages were successfully stored",
            "i couldn't find enough source text",
            # A provisional single-source extract is not a completed answer.
            # Let the normal fallback path check strong stored research/RAG.
            "provisional online finding",
        )
        return not normalized.startswith(unreliable_prefixes)

    @staticmethod
    def _local_wikipedia_query_variants(query):
        """Create conservative, generic subject variants for local lookup."""
        profile = ResearchQueryIntelligence().analyze(query)
        topic = (profile.topic or str(query)).strip()
        variants = [str(query).strip(), topic]
        # Page-type words qualify an entity; they are not normally part of its
        # encyclopedia title. Remove only a trailing qualifier, never a name.
        relaxed = re.sub(
            r"\s+(?:movie|film|book|novel|series|tv\s+show|song|album|"
            r"video\s+game|mathematics|maths)\s*$",
            "", topic, flags=re.I,
        ).strip()
        if relaxed and relaxed.casefold() != topic.casefold():
            variants.append(relaxed)
        result = []
        seen = set()
        for item in variants:
            key = " ".join(item.casefold().split())
            if key and key not in seen:
                seen.add(key)
                result.append(item)
        return tuple(result)

    def _find_local_wikipedia_answer(self, query, answer_mode="normal"):
        """Return a relevant local encyclopedia answer, including for :online misses."""
        best = None
        best_query = ""
        best_score = -1.0
        for candidate_query in self._local_wikipedia_query_variants(query):
            try:
                articles = self.wikipedia.search(candidate_query)
            except Exception:
                articles = []
            if not isinstance(articles, (list, tuple)):
                continue
            for article in articles[:5]:
                title = getattr(article, "title", "")
                body = getattr(article, "body", "")
                if not title or not body:
                    continue
                if ResearchQueryIntelligence.title_scope_mismatch(
                    candidate_query, title
                ):
                    continue
                title_score = self.wikipedia.match_score(
                    candidate_query, title
                )
                query_terms = self.wikipedia._terms(candidate_query)
                required = 0.70 if len(query_terms) <= 2 else 0.60
                if title_score < required:
                    continue
                score = title_score + (0.05 if title.casefold() == candidate_query.casefold() else 0)
                if score > best_score:
                    best, best_query, best_score = article, candidate_query, score
        if best is None:
            return None
        answer = self.wikipedia.answer(
            best, best_query, answer_mode=answer_mode
        )
        if not answer:
            return None
        self.last_topic = best.title
        source_label = (
            "Local Wikidata structured-data cache (CC0)."
            if getattr(best, "source", "wikipedia") == "wikidata"
            else "Local Crossref scholarly metadata cache."
            if getattr(best, "source", "wikipedia") == "crossref"
            else "Local Simple English Wikipedia database (offline)."
        )
        return answer + f"\n\nSource: {source_label}"

    def _find_local_fallback_answer(
        self, query, answer_mode="normal", personal_query=False,
        allow_stack=False, intent="question", local_result=None,
        retrieval_attempted=False, stored_response=None,
        stored_response_attempted=False,
    ):
        """Last-resort retrieval across JARVIS's local stores after a web miss."""
        if stored_response_attempted:
            stored = stored_response
        else:
            try:
                stored = self._research_response(
                    query, answer_mode, include_stack=bool(personal_query or allow_stack)
                )
            except Exception:
                stored = None
        if stored:
            return stored

        if retrieval_attempted:
            result = local_result
        else:
            try:
                result = self.retrieval.retrieve(
                    query, include_stack=bool(personal_query or allow_stack)
                )
            except Exception:
                result = None
        if not isinstance(result, dict):
            return None

        source = result.get("source")
        item = result.get("item")
        if not isinstance(item, dict):
            return None
        topic = str(item.get("topic", "Stored local knowledge")).strip()
        if source == "stack":
            if not (personal_query or allow_stack):
                return None
            content = str(item.get("content", "")).strip()
            if not content:
                return None
            formatted = build_extractive_answer(
                [content], query, answer_mode, title=topic
            )
            if not formatted.text:
                return None
            self.last_topic = topic
            return (
                f"From private Stack Memory — {topic}:\n\n{formatted.text}"
                "\n\nSource: Local private memory."
            )

        # Only verified public research notes may answer general factual queries.
        if source != "knowledge" or item.get("source") != "verified_research":
            return None
        parts = [
            item.get("summary", ""), item.get("purpose", ""),
            item.get("example", ""), item.get("when_to_use", ""),
            item.get("cautions", ""),
        ]
        formatted = build_extractive_answer(
            parts, query, answer_mode, title=topic
        )
        if not formatted.text or formatted.word_count == 0:
            return None
        self.last_topic = topic
        return (
            f"From saved verified local knowledge — {topic}:\n\n"
            f"{formatted.text}\n\nSource: JARVIS verified knowledge store."
        )

    @staticmethod
    def _answer_sentences(value):
        if not isinstance(value, str):
            return ()
        value = re.sub(r"(?im)^\s*(?:sources?|evidence source):.*$", "", value)
        value = re.sub(
            r"(?is)^\s*(?:online research (?:answer|summary(?: \(extractive\))?)|"
            r"from the local simple english wikipedia article \"?[^:\n]+):\s*",
            "", value,
        )
        value = re.sub(r"(?im)^\s*source: local simple english wikipedia.*$", "", value)
        return tuple(
            part.strip(" -•\t\n")
            for part in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", value)
            if len(part.split()) >= 5
        )

    @staticmethod
    def _normalized_source_url(value):
        value = str(value or "").strip()
        return value.split("#", 1)[0].rstrip("/").casefold()

    @classmethod
    def _providers_for_findings(cls, report, findings=()):
        sources = getattr(report, "sources", ()) or ()
        evidence_urls = set()
        for finding in findings or ():
            for field in ("source_urls", "canonical_urls"):
                for url in getattr(finding, field, ()) or ():
                    normalized = cls._normalized_source_url(url)
                    if normalized:
                        evidence_urls.add(normalized)
        providers = set()
        for source in sources:
            provider = str(getattr(source, "provider", "")).strip().casefold()
            if (
                not provider
                or provider == "same-site crawler"
                or getattr(source, "ingestion_result", None) is None
            ):
                continue
            source_urls = {
                cls._normalized_source_url(getattr(source, "url", "")),
            }
            ingestion = getattr(source, "ingestion_result", None)
            extraction = getattr(ingestion, "extraction", None)
            source_urls.update({
                cls._normalized_source_url(getattr(extraction, "url", "")),
                cls._normalized_source_url(getattr(extraction, "canonical_url", "")),
            })
            source_urls.discard("")
            if evidence_urls and source_urls.isdisjoint(evidence_urls):
                continue
            providers.add(provider)
        # If URL normalization/redirect metadata prevents exact attribution,
        # fall back to the successful provider set rather than suppressing an
        # otherwise usable one-provider answer.
        if not providers and evidence_urls:
            return {
                str(getattr(item, "provider", "")).strip().casefold()
                for item in sources
                if getattr(item, "ingestion_result", None) is not None
                and getattr(item, "provider", "")
                and str(getattr(item, "provider", "")).casefold() != "same-site crawler"
            }
        return providers

    def _crosscheck_single_provider_answer(
        self, query, online_answer, report, answer_mode="normal",
        evidence_findings=(),
    ):
        """Silently compare a sole-provider answer with local encyclopedia evidence.

        A provisional provider answer is emitted before the local comparison.
        A match records internal corroboration. A mismatch never replaces or
        weakens the provider answer; no local claim is mixed into the response.
        """
        providers = self._providers_for_findings(report, evidence_findings)
        if len(providers) != 1:
            self.last_answer_crosscheck = "not_applicable"
            return online_answer

        # In the interactive CLI this displays the available provider answer
        # immediately. The local comparison runs next and is not narrated.
        if callable(self.progress_callback):
            try:
                self.last_provisional_answer = online_answer
                self.progress_callback("__JARVIS_PROVISIONAL_ANSWER__\n" + online_answer)
            except Exception:
                self.last_provisional_answer = None

        try:
            local_answer = self._find_local_wikipedia_answer(query, answer_mode)
        except Exception:
            local_answer = None
        if not local_answer:
            self.last_answer_crosscheck = "local_unavailable"
            return online_answer
        online_sentences = self._answer_sentences(online_answer)
        local_sentences = self._answer_sentences(local_answer)
        matched = any(
            AnswerConsensus.equivalent(first, second)
            for first in online_sentences for second in local_sentences
        )
        self.last_answer_crosscheck = "matched" if matched else "provider_only"
        return online_answer

    @staticmethod
    def _is_complex_research_query(query):
        normalized = " ".join(str(query).casefold().split())
        markers = (
            "compare ", "difference between ", "pros and cons",
            "advantages and disadvantages", "benefits and drawbacks",
            "impact of ", "effects of ", "causes of ", "challenges of ",
            "evaluate ", "analyse ", "analyze ", "analysis of ",
            "history of ", "development of ", "explain in detail",
            "how does ", "how do ", "why does ",
        )
        word_count = len(re.findall(r"[a-z0-9]+", normalized))
        return word_count >= 12 or any(
            marker in normalized for marker in markers
        )

    @staticmethod
    def _needs_fresh_research(query):
        pattern = (
            r"\b(current|currently|latest|today|tonight|now|recent|"
            r"recently|newest|up.to.date|as.of|this.year|price|weather|"
            r"news|score|schedule|exchange.rate|stock.price|version|"
            r"highest|tallest|largest|biggest|ranking|ranked|world.record)\b|"
            r"\bcapital\s+(?:of|city)\b"
        )
        return bool(re.search(pattern, query, re.I))

    def _save_last_report(self, filename=None):
        if not self.last_research_report_text:
            return None
        return self.report_writer.save(
            self.last_research_query or "research",
            self.last_research_report_text,
            filename=filename,
        )

    @staticmethod
    def _parse_criteria(value):
        parts = re.split(r",|\band\b|\bor\b", value, flags=re.I)
        criteria = []
        for part in parts:
            name = part.strip(" .?!\t")
            if name and name.casefold() not in {item.casefold() for item in criteria}:
                criteria.append(name)
        return criteria

    def _start_decision(self, query):
        pattern = (
            r"^(?:please\s+)?(?:compare|decide between|help me choose between)\s+"
            r"(.+?)\s+(?:vs\.?|versus|and)\s+(.+?)\s+"
            r"(?:by|using|based on)\s+(.+?)\s*[?.!]*$"
        )
        match = re.match(pattern, query.strip(), re.I)
        if not match:
            return None
        first, second, raw_criteria = (part.strip() for part in match.groups())
        criteria = self._parse_criteria(raw_criteria)
        if not first or not second or first.casefold() == second.casefold() or not criteria:
            return None
        self.pending_decision = {
            "alternatives": (first, second),
            "criteria": tuple(criteria),
        }
        criterion_text = ", ".join(criteria)
        return (
            "decision_input",
            "I can compare these options, but I will not invent their scores.\n"
            f"Options: {first} and {second}\n"
            f"Criteria: {criterion_text}\n\n"
            "Give each option a preference score from 0 to 10 (10 = better), "
            "using this format:\n"
            f"{first}: " + ", ".join(f"{name}=8" for name in criteria) + ";\n"
            f"{second}: " + ", ".join(f"{name}=6" for name in criteria) + ".\n"
            "You may type cancel to stop."
        )

    def _accept_decision_scores(self, text):
        pending = self.pending_decision
        if not pending:
            return None
        if text.strip().lower() in {"cancel", "cancel decision", "stop"}:
            self.pending_decision = None
            return "decision_cancelled", "The decision comparison has been cancelled."

        scores_by_name = {}
        for segment in re.split(r"[;\n]+", text):
            if not segment.strip():
                continue
            option, separator, values = segment.partition(":")
            if not separator:
                return "decision_input", "Use 'Option: criterion=score, criterion=score' for each option."
            matched = next((name for name in pending["alternatives"] if name.casefold() == option.strip().casefold()), None)
            if matched is None:
                return "decision_input", f"Unknown option '{option.strip()}'. Use: {', '.join(pending['alternatives'])}."
            values_map = {}
            for field in values.split(","):
                key, equal, raw_score = field.partition("=")
                if not equal:
                    return "decision_input", "Each score must use criterion=number, with scores from 0 to 10."
                criterion = next((name for name in pending["criteria"] if name.casefold() == key.strip().casefold()), None)
                if criterion is None:
                    return "decision_input", f"Unknown criterion '{key.strip()}'. Expected: {', '.join(pending['criteria'])}."
                try:
                    score = float(raw_score.strip())
                except ValueError:
                    return "decision_input", f"Score for {criterion} must be a number from 0 to 10."
                if not 0 <= score <= 10:
                    return "decision_input", f"Score for {criterion} must be between 0 and 10."
                values_map[criterion] = score
            scores_by_name[matched] = values_map

        if set(scores_by_name) != set(pending["alternatives"]):
            missing = [name for name in pending["alternatives"] if name not in scores_by_name]
            return "decision_input", f"Scores are still needed for: {', '.join(missing)}. Use one line per option."

        for option in pending["alternatives"]:
            missing = set(pending["criteria"]) - set(scores_by_name[option])
            if missing:
                return "decision_input", f"Missing scores for {option}: {', '.join(sorted(missing))}."

        alternatives = [
            DecisionAlternative(name, scores_by_name[name])
            for name in pending["alternatives"]
        ]
        criteria = [DecisionCriterion(name) for name in pending["criteria"]]
        result = self.decision_engine.compare(alternatives, criteria)
        self.pending_decision = None
        lines = ["Decision comparison:", result.rationale, "", "Weighted scores:"]
        for name, score, breakdown in result.scores:
            lines.append(f"- {name}: {score:.2f}/10")
            for criterion, raw_score, contribution in breakdown:
                lines.append(f"  {criterion}: supplied score {raw_score:g}/10")
        lines.append("\nThis result depends on the scores and criteria you supplied.")
        if result.winner:
            lines.append(f"Suggested option: {result.winner}")
        elif result.tied:
            lines.append("Top options are tied: " + ", ".join(result.tied))
        return "decision_result", "\n".join(lines)

    def _run_web_search(self, query, max_results=10):
        if self.research_engine is None:
            ingestion = DocumentIngestion(store=self.document_store)
            self.research_engine = DeepResearchEngine(ingestion=ingestion)
        report = self.research_engine.search(query, max_results=max_results)
        self.last_search_query = query
        self.last_search_results = tuple(report.results)
        if not report.results:
            lines = [f"Search results for: {report.query}", "", "No sufficiently relevant results were returned by the configured search providers."]
            if report.errors:
                lines.append("Provider status:")
                for item in report.errors[:4]:
                    lines.append(f"- {item.get('source', 'provider')}: {item.get('error', 'unavailable')}")
            return "\n".join(lines)

        lines = [
            f"Search results for: {report.query}",
            f"{len(report.results)} results from available providers", "",
        ]
        for index, item in enumerate(report.results, start=1):
            lines.append(f"{index}. {item.title}")
            if item.snippet:
                lines.append(f"   {item.snippet.strip()}")
            lines.append(f"   {item.url}")
            lines.append(f"   Source: {item.source} | Relevance: {item.relevance_score:.2f}")
            if item.source_type:
                lines.append(f"   Publisher signal: {item.source_type}")
            if item.source_signals:
                lines.append("   Signals: " + ", ".join(item.source_signals))
            lines.append("")
        lines.append(
            f"Search coverage: {report.queries_attempted} query variants, "
            f"{report.search_result_count} raw provider hits, "
            f"{len(report.rejected_results)} filtered candidate(s)."
        )
        if any(item.source_signals for item in report.results):
            lines.append(
                "Publisher signals are descriptive metadata, not proof of factual accuracy."
            )
        if report.errors:
            lines.append("Some providers were unavailable:")
            for item in report.errors[:3]:
                lines.append(f"- {item.get('source', 'provider')}: {item.get('error', 'unavailable')}")
        return "\n".join(lines).rstrip()

    def _run_local_search(self, query, max_results=10):
        if not isinstance(query, str) or not query.strip():
            return "local_search_help", "Use: search local <topic or question>"
        results = self.document_store.find_chunks(query.strip(), limit=max_results)
        self.last_search_query = None
        self.last_search_results = ()
        if not results:
            return "local_search_results", (
                f"Local search results for: {query}\n\n"
                "No matching passages are currently stored in the local research index. "
                "Use `search <query>` to discover web pages, then `open <number>` to index a relevant result."
            )
        lines = [
            f"Local search results for: {query}",
            f"{len(results)} ranked passage(s) from the local research index", "",
        ]
        for index, item in enumerate(results, start=1):
            title = item.get("title") or "Untitled document"
            section = item.get("section_title") or ""
            heading_path = " > ".join(item.get("heading_path") or ())
            lines.append(f"{index}. {title}")
            if section or heading_path:
                label = section or heading_path
                if section and heading_path and section != heading_path:
                    label = f"{section} ({heading_path})"
                lines.append(f"   Section: {label}")
            excerpt = " ".join(str(item.get("text", "")).split())
            lines.append(f"   {excerpt[:600]}" + ("..." if len(excerpt) > 600 else ""))
            if item.get("source_url"):
                lines.append(f"   Source: {item['source_url']}")
            score = item.get("bm25_score")
            if isinstance(score, (int, float)):
                lines.append(f"   Local relevance: {score:.3f} (BM25-derived)")
            lines.append("")
        return "local_search_results", "\n".join(lines).rstrip()

    def _open_search_result(self, number):
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            return "open_error", "Use: open <result number>"
        if number > len(self.last_search_results):
            return "open_error", "That result number is not in the latest search results. Run a search and choose a listed number."
        if self.research_engine is None:
            ingestion = DocumentIngestion(store=self.document_store)
            self.research_engine = DeepResearchEngine(ingestion=ingestion)

        engine = self.research_engine
        ingestion = getattr(engine, "ingestion", None)
        if ingestion is None or not callable(getattr(ingestion, "ingest_extraction", None)):
            return "open_error", "Page opening is unavailable because the configured research engine has no document-ingestion pipeline."

        result = self.last_search_results[number - 1]
        url = getattr(result, "url", "")
        try:
            from tools.search.quality import SearchQuality
            quality = getattr(getattr(engine, "search_manager", None), "quality", None)
            if quality is None:
                quality = SearchQuality()
            if not quality.validate_url(url):
                return "open_rejected", "The selected result has an invalid or unsupported URL and was not opened."

            extraction = ingestion.extractor.extract(url, same_host=True)
            evaluation = quality.evaluate_text(
                self.last_search_query or getattr(result, "title", ""),
                title=getattr(extraction, "title", ""),
                snippet=getattr(result, "snippet", ""),
                body=getattr(extraction, "text", ""),
                require_body_evidence=True,
            )
            if not evaluation.get("relevant"):
                return "open_rejected", (
                    "The fetched page did not contain enough evidence for the original search query. "
                    "It was not added to the local index."
                )

            stored = ingestion.ingest_extraction(extraction)
        except Exception as error:
            return "open_error", f"Could not open this search result: {error}"

        page_title = getattr(extraction, "title", "") or getattr(result, "title", "Untitled page")
        body = " ".join(str(getattr(extraction, "text", "")).split())
        excerpt = body[:5000].rstrip()
        if len(body) > len(excerpt):
            excerpt += "... [page excerpt truncated]"
        if not excerpt:
            excerpt = "The page was relevant but contained no readable text excerpt."
        return "opened_page", (
            f"{page_title}\n{getattr(extraction, 'url', url)}\n\n"
            f"{excerpt}\n\n"
            f"Saved to local search index as document {stored.document_id}. "
            "The extracted text is source material, not independently verified fact."
        )

    def process(self, text):
        raw = text.strip()
        q = raw.lower().strip().rstrip(".!?").strip()

        casual_pattern = (
            r"(?:what'?s up|sup|how are you|how'?s it going)"
            r"|(?:hello|hi|hey)\s+(?:what'?s up|how are you|how'?s it going)"
        )
        if re.fullmatch(casual_pattern, q):
            return "casual", self.conversation.respond(
                "casual", None, self.memory
            )

        greeting_pattern = (
            r"(?:hello|hi|hey|hullo)"
            r"(?:\s+(?:jarvis|[a-z][a-z'-]*))?"
            r"(?:\s+(?:what'?s up|how are you|good morning|good afternoon|good evening))?"
        )
        if re.fullmatch(greeting_pattern, q):
            greeting_text = q
            address_greeting = re.fullmatch(
                r"(?:hello|hi|hey|hullo)\s+jarvis\s+(good morning|good afternoon|good evening)",
                q,
            )
            if address_greeting:
                greeting_text = address_greeting.group(1)
            elif re.match(r"^(?:hello|hi|hey|hullo) jarvis\b", q):
                greeting_text = q.split()[0]
            return "greeting", self.conversation.respond(
                "greeting", greeting_text, self.memory
            )

        if self.pending_decision is not None:
            return self._accept_decision_scores(raw)

        if q == "save report" or q == "save research report":
            try:
                path = self._save_last_report()
            except OSError:
                return "report_error", "I could not write the report to the reports folder. Check storage permissions and free space."
            if path is None:
                return "report_missing", "There is no completed research report to save yet. Run a research query first."
            return "report_saved", f"Research report saved: {path}"

        if q.startswith("save report as ") or q.startswith("save research as "):
            filename = raw.split(" as ", 1)[1].strip()
            if not filename:
                return "report_help", "Provide a filename after 'save report as'."
            try:
                path = self._save_last_report(filename)
            except OSError:
                return "report_error", "I could not write the report to the reports folder. Check storage permissions and free space."
            if path is None:
                return "report_missing", "There is no completed research report to save yet. Run a research query first."
            return "report_saved", f"Research report saved: {path}"

        if self.learning.active:
            if q in {"exit", "quit", "stop", "goodbye", "bye"}:
                self.learning.cancel()
                return "exit", "Learning cancelled. Goodbye."

            if q in {"cancel", "cancel learning"}:
                self.learning.cancel()
                return "cancel", "The learning session has been cancelled."

            saved, response, topic = self.learning.accept(
                raw, self.knowledge
            )

            if saved:
                self.last_topic = topic

            return "learning", response

        if q == "index status":
            try:
                documents = self.document_store.count_documents()
                chunks = self.document_store.count_chunks()
                stale = self.document_store.find_stale_documents(limit=100000)
                return "index_status", (
                    f"Local research index\nDocuments: {documents}\n"
                    f"Searchable passages: {chunks}\n"
                    f"Stale documents (30-day policy): {len(stale)}"
                )
            except Exception as error:
                return "index_error", f"Could not read search index status: {error}"

        if q == "refresh index":
            try:
                if self.research_engine is None:
                    ingestion = DocumentIngestion(store=self.document_store)
                    self.research_engine = DeepResearchEngine(ingestion=ingestion)
                report = self.research_engine.refresh_stale_documents(
                    max_age_days=30, limit=10
                )
                lines = [
                    "Search index refresh complete.",
                    f"Stale pages checked: {report.requested}",
                    f"Pages refreshed: {report.refreshed}",
                    f"Pages skipped: {report.unchanged_or_skipped}",
                    f"Errors: {len(report.errors)}",
                ]
                for item in report.errors[:3]:
                    lines.append(f"- {item.get('url', 'page')}: {item.get('error', 'refresh failed')}")
                return "index_refreshed", "\n".join(lines)
            except Exception as error:
                return "index_error", f"Could not refresh the search index: {error}"

        open_match = re.fullmatch(r"open(?:\s*:\s*|\s+)(\d+)", q)
        if open_match:
            return self._open_search_result(int(open_match.group(1)))

        if q == "open":
            return "open_help", "Use: open <result number> after running a search."

        if q == "search":
            return "search_help", "Use: search <topic or question> or search local <topic or question>"

        if q.startswith("search local "):
            local_query = raw[len("search local "):].strip()
            return self._run_local_search(local_query)

        if q.startswith("search "):
            search_query = self.spell_corrector.correct(raw[len("search "):].strip()).corrected.strip()
            if not search_query:
                return "search_help", "Provide a topic after search."
            if self._is_personal_query(search_query):
                return "search_blocked", "I will not send personal information to public web search. Use local recall for personal memory."
            try:
                return "search_results", self._run_web_search(search_query)
            except Exception as error:
                return "search_error", f"Web search could not complete: {error}"

        if q == "research":
            return "research_help", (
                "Tell me what to investigate using:\n"
                "research <topic or question>\n"
                "Example: research compare Python and Java"
            )

        if q.startswith("research "):
            research_options = parse_query_options(raw[len("research "):])
            research_query = self.spell_corrector.correct(
                research_options.query.strip()
            ).corrected.strip()
            if not research_query:
                return "research_help", (
                    "Provide a topic after research."
                )
            if self._is_personal_query(research_query):
                return "research_blocked", (
                    "This appears to be a personal query. I will not send "
                    "personal information to web search. Check local memory "
                    "with recall or ask what I remember about you."
                )
            try:
                return "research", self._run_deep_research(
                    research_query,
                    concise=(research_options.answer_mode != "normal"),
                    answer_mode=research_options.answer_mode,
                )
            except Exception as error:
                return "research_error", f"Research could not be completed: {error}"

        options = parse_query_options(raw)
        raw = self.spell_corrector.correct(options.query).corrected.strip()
        answer_mode = options.answer_mode
        force_online = options.force_online
        q = raw.lower().strip().rstrip(".!?").strip()

        calculation = calculate_query(raw)
        if calculation is not None:
            return "calculation", calculation

        decision_request = self._start_decision(raw)
        if decision_request is not None:
            return decision_request

        intent, data = decide(raw)
        # Only question/explanation intents enter topic understanding. This
        # prevents chat commands, greetings and praise from being reclassified
        # as knowledge questions and leaking into Wikipedia/RAG.
        if intent in {"question", "explain"}:
            plan = self.query_engine.understand(raw, self.last_topic)
            intent = plan.intent
            if intent in {"question", "explain"}:
                data = plan.topic

        if intent == "learn_topic":
            return "learning", self.learning.start(data)

        if intent == "learn_help":
            return "learn_help", (
                "Start a structured learning session with:\n"
                "learn <topic>\n\n"
                "Example: learn CSS flexbox\n"
                "You can type skip for optional sections or cancel to stop."
            )

        if intent == "cancel":
            return "cancel", "There is no active learning session."

        if intent in {"explain", "question"}:
            full_form_query = bool(re.match(
                r"^(?:(?:what is|what's|whats)\s+(?:the\s+)?|)full form of\s+\S",
                q,
            ))
            query = raw if full_form_query else (data or self.last_topic)
            # Reuse recent context for a short follow-up. This is a generic
            # term-overlap rule, not a subject-specific answer shortcut.
            if force_online and query and self.last_topic:
                query_terms = set(ResearchQueryIntelligence.normalize_terms(query))
                context_terms = [
                    term for term in ResearchQueryIntelligence.normalize_terms(self.last_topic)
                    if term not in query_terms
                ]
                if len(query_terms) == 1 and context_terms:
                    query = f"{query} {' '.join(context_terms[:4])}"
            if not query:
                return intent, "Which topic should I explain?" if intent == "explain" else "What would you like to know?"

            personal_query = self._is_personal_query(raw)
            query_profile = ResearchQueryIntelligence().analyze(query)
            explicit_ambiguous_form = (
                raw.casefold().strip(" .?!") == query.casefold()
                or raw.casefold().startswith(("what is ", "what are ", "what do you mean by "))
            )
            if query_profile.is_gibberish:
                return "clarification", query_profile.clarification
            if query_profile.requires_clarification and explicit_ambiguous_form:
                return intent, query_profile.clarification
            if force_online and personal_query:
                return intent, (
                    "This appears to be a personal query. I will not send "
                    "personal information to web search. Check local memory "
                    "with recall or ask what I remember about you."
                )
            fresh_query = (
                self._needs_fresh_research(raw)
                or force_online
                or full_form_query
            )
            research_attempted = False
            research_fallback_text = None

            # Local-first routing: stable public questions can use explicitly verified
            # research and cached documents, while user-taught Stack Memory is
            # reserved for personal or explicit recall queries. This prevents
            # a private note from silently replacing public factual research.
            allow_stack = (
                personal_query
                or q.startswith("recall ")
                or q.startswith("what do you remember about ")
            )
            local_result = (
                None if force_online or full_form_query
                else self.retrieval.retrieve(
                    query, include_stack=allow_stack
                )
            )
            if not isinstance(local_result, dict):
                local_result = None
            if (
                local_result is not None
                and local_result.get("source") == "stack"
                and not allow_stack
            ):
                local_result = None
            # User-taught notes are personal/curated memory, not a substitute
            # for public web evidence. General questions may use only reviewed
            # research records and indexed public documents.
            if (
                local_result is not None
                and local_result.get("source") == "knowledge"
                and local_result.get("item", {}).get("source") != "verified_research"
                and not (personal_query or allow_stack)
            ):
                local_result = None
            if local_result is not None and (not fresh_query or personal_query):
                source = local_result["source"]
                item = local_result["item"]
                self.last_topic = item["topic"]
                if answer_mode != "normal":
                    if source == "knowledge":
                        parts = [
                            item.get("summary", ""), item.get("purpose", ""),
                            item.get("example", ""), item.get("when_to_use", ""),
                            item.get("cautions", ""),
                        ]
                    else:
                        parts = [item.get("content", "")]
                    formatted = build_extractive_answer(
                        parts, query, answer_mode, title=item["topic"]
                    )
                    may_research_general = (
                        source == "knowledge"
                        and item.get("source") == "verified_research"
                        and self.auto_research
                        and not personal_query
                    )
                    if not (may_research_general and not formatted.complete):
                        answer = f"{item['topic']} (local knowledge):\n\n{formatted.text}"
                        return intent, answer
                elif source == "knowledge":
                    answer = explain(item, detailed=(intent == "explain"))
                    return intent, answer
                elif intent == "explain":
                    answer = (
                        f"I have only a short fact about {item['topic']} in Stack Memory:\n"
                        f"{item['content']}\n\n"
                        "I need more detailed information before I can provide a reliable full explanation."
                    )
                    return intent, answer
                else:
                    answer = f"From Stack Memory — {item['topic']}:\n{item['content']}"
                    return intent, answer

            # Prefer an exact-title local encyclopedia article for stable
            # questions. A partial article may still fall through to web
            # research when the user requested a longer/deeper answer.
            if not fresh_query and not personal_query and not force_online and not full_form_query:
                wiki_articles = []
                for local_query in self._local_wikipedia_query_variants(query):
                    wiki_articles = self.wikipedia.search(local_query)
                    if wiki_articles:
                        query = local_query
                        break
                if not isinstance(wiki_articles, (list, tuple)):
                    wiki_articles = []
                if wiki_articles:
                    best = wiki_articles[0]
                    title_match = self.wikipedia.match_score(query, best.title)
                    title_scope_mismatch = ResearchQueryIntelligence.title_scope_mismatch(
                        query, best.title
                    )
                    query_terms = self.wikipedia._terms(query)
                    normalized_query_title = re.sub(
                        r"[^a-z0-9]+", " ", query.casefold()
                    ).strip()
                    normalized_article_title = re.sub(
                        r"[^a-z0-9]+", " ", best.title.casefold()
                    ).strip()
                    title_is_relevant = (
                        normalized_article_title == normalized_query_title
                        if len(query_terms) == 1
                        else title_match >= 0.75
                    )
                    if title_is_relevant and not title_scope_mismatch:
                        local_answer_complete = True
                        if answer_mode != "normal":
                            local_formatted = build_extractive_answer(
                                [best.body], query, answer_mode,
                                title=best.title,
                            )
                            local_answer_complete = local_formatted.complete
                        if local_answer_complete or not self.auto_research:
                            wiki_answer = self.wikipedia.answer(
                                best, query, answer_mode=answer_mode
                            )
                            if wiki_answer:
                                self.last_topic = best.title
                                source_label = (
                                    "Local Wikidata structured-data cache (CC0)."
                                    if getattr(best, "source", "wikipedia") == "wikidata"
                                    else "Local Crossref scholarly metadata cache."
                                    if getattr(best, "source", "wikipedia") == "crossref"
                                    else "Local Simple English Wikipedia database (offline)."
                                )
                                return intent, wiki_answer + f"\n\nSource: {source_label}"

            # Search the local index of previously researched documents before
            # requesting the same pages again. Fresh and explicit-online queries
            # skip this cache to avoid stale answers.
            stored_response = (
                None if force_online or full_form_query
                else self._research_response(
                    query, answer_mode, include_stack=allow_stack
                )
            )
            if stored_response and (not fresh_query or personal_query):
                return intent, stored_response

            if personal_query:
                return intent, (
                    "I could not find enough information in local memory or "
                    "stored documents to answer that personal question. "
                    "I will not send personal information to web search."
                )

            # Online research is the fallback for a local miss and the primary
            # path for freshness-sensitive or explicitly online questions.
            if (self.auto_research or force_online) and not research_attempted:
                research_attempted = True
                try:
                    complex_prompt = self._is_complex_research_query(raw)
                    full_question = bool(re.match(
                        r"^(?:what|who|where|when|why|how|which|define|meaning)\b",
                        raw, re.I,
                    ))
                    topic_is_preserved = bool(
                        query and query.casefold() in raw.casefold()
                    )
                    research_query = (
                        raw if complex_prompt or (full_question and topic_is_preserved)
                        else query
                    )
                    research_fallback_text = self._run_deep_research(
                        research_query,
                        concise=not complex_prompt,
                        answer_mode=answer_mode,
                    )
                except Exception as error:
                    research_fallback_text = (
                        "Automatic online research could not complete. "
                        f"Reason: {error}"
                    )
                    self.last_research_query = query
                    self.last_research_report_text = research_fallback_text
                if self._is_research_answer(research_fallback_text):
                    return intent, research_fallback_text

            # An explicit :online request controls the first attempt, not the
            # final fallback. If web research cannot produce a usable answer,
            # silently query the local Simple English Wikipedia index.
            if research_fallback_text and not self._is_research_answer(
                research_fallback_text
            ):
                local_wikipedia_answer = self._find_local_wikipedia_answer(
                    query, answer_mode
                )
                if local_wikipedia_answer:
                    return intent, local_wikipedia_answer
                local_fallback = self._find_local_fallback_answer(
                    query, answer_mode, personal_query, allow_stack, intent,
                    local_result, not (force_online or full_form_query),
                    stored_response, not (force_online or full_form_query),
                )
                if local_fallback:
                    return intent, local_fallback

            if stored_response:
                return intent, stored_response

            if research_fallback_text:
                return intent, research_fallback_text

            # Explicit-online and normal questions must still receive a useful
            # response when web providers return no usable evidence.
            local_fallback = self._find_local_fallback_answer(
                query, answer_mode, personal_query, allow_stack, intent,
                local_result, not (force_online or full_form_query),
                stored_response, not (force_online or full_form_query),
            )
            if local_fallback:
                return intent, local_fallback
            return intent, (
                "I could not find enough reliable information online or in "
                "JARVIS's local knowledge database to answer that accurately. "
                "Please try a more specific question or retry when internet access is available."
            )

        return intent, self.conversation.respond(
            intent, data, self.memory
        )

    def compare_alternatives(self, alternatives, criteria):
        """Compare decision alternatives using weighted criteria."""
        return self.decision_engine.compare(alternatives, criteria)
