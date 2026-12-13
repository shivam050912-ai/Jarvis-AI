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
from intelligence.decision_engine import DecisionEngine

class JARVISBrain:
    def __init__(self, db_path=None, research_engine=None):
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
        self.last_topic = None
        self.query_engine = QueryUnderstandingEngine()
        self.reasoning = ReasoningEngine()
        self.decision_engine = DecisionEngine()
        self.research_engine = research_engine

    def _run_deep_research(self, query):
        if self.research_engine is None:
            ingestion = DocumentIngestion(
                store=self.document_store
            )
            self.research_engine = DeepResearchEngine(
                ingestion=ingestion
            )

        report = self.research_engine.research(query)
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
            for source in report.sources:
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

        return "\n".join(lines)

    def _reasoning_response(self, query):
        result = self.reasoning.reason_with_rag(
            ReasoningProblem(question=query),
            self.rag,
        )

        if not result.relevant_evidence:
            return None

        lines = [
            "Reasoning conclusion:",
            result.text,
            "",
            f"Uncertainty: {result.uncertainty}",
            f"Rationale: {result.rationale}",
            "",
            "Relevant evidence:",
        ]

        for item in result.relevant_evidence:
            lines.append(f"- {item.text}")
            if item.source:
                lines.append(f"  Source: {item.source}")

        return "\n".join(lines)

    def _research_response(self, query):
        context = self.rag.build_context(query)

        if not context["result_count"]:
            return None

        sources = []
        for source in context["sources"]:
            if source["source"] == "document":
                sources.append(
                    "- Research document (not yet been independently "
                    f"verified): {source['title']} — {source['source_url']}"
                )
            elif source["source"] == "knowledge":
                sources.append(
                    f"- Knowledge Base: "
                    f"{source.get('topic', 'Stored information')}"
                )
            elif source["source"] == "stack":
                sources.append(
                    f"- Stack Memory: "
                    f"{source.get('topic', 'Personal information')}"
                )

        first = context["sources"][0]
        self.last_topic = (
            first.get("topic")
            or first.get("title")
            or self.last_topic
        )

        return (
            "I found relevant stored information.\n\n"
            + context["context"]
            + "\n\nSources:\n"
            + "\n".join(sources)
        )

    def process(self, text):
        raw = text.strip()
        q = raw.lower().strip().rstrip(".!?").strip()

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

        if q == "research":
            return "research_help", (
                "Tell me what to investigate using:\n"
                "research <topic or question>\n"
                "Example: research compare Python and Java"
            )

        if q.startswith("research "):
            research_query = raw[len("research "):].strip()
            if not research_query:
                return "research_help", (
                    "Provide a topic after research."
                )
            return "research", self._run_deep_research(
                research_query
            )

        intent, data = decide(raw)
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

        if intent == "explain":
            topic = data or self.last_topic

            if not topic:
                return intent, "Which topic should I explain?"

            result = self.retrieval.retrieve(topic)

            if result and result["source"] == "knowledge":
                item = result["item"]
                self.last_topic = item["topic"]
                return intent, explain(item, detailed=True)

            if result and result["source"] == "stack":
                saved = result["item"]
                self.last_topic = saved["topic"]
                return intent, (
                    f"I have only a short fact about {saved['topic']} "
                    "in Stack Memory:\n"
                    f"{saved['content']}\n\n"
                    "I need more detailed information before I can "
                    "provide a reliable full explanation."
                )

            research = self._research_response(topic)
            if research:
                reasoning = self._reasoning_response(topic)
                if reasoning:
                    research += "\n\n" + reasoning
                return intent, research

            return intent, (
                f"I do not have a detailed knowledge record for "
                f"'{topic}' yet. You can teach me using:\n"
                f"learn {topic}"
            )

        if intent == "question":
            result = self.retrieval.retrieve(data)

            if result and result["source"] == "knowledge":
                item = result["item"]
                self.last_topic = item["topic"]
                return intent, explain(item, detailed=False)

            if result and result["source"] == "stack":
                saved = result["item"]
                self.last_topic = saved["topic"]
                return intent, (
                    f"From Stack Memory — {saved['topic']}:\n"
                    f"{saved['content']}"
                )

        if intent == "question":
            research = self._research_response(data)
            if research:
                reasoning = self._reasoning_response(data)
                if reasoning:
                    research += "\n\n" + reasoning
                return intent, research

        return intent, self.conversation.respond(
            intent, data, self.memory
        )

    def compare_alternatives(self, alternatives, criteria):
        """Compare decision alternatives using weighted criteria."""
        return self.decision_engine.compare(alternatives, criteria)
