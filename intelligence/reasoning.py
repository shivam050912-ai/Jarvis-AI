from intelligence.reasoning_models import (
    ReasoningProblem,
    ReasoningEvidence,
    ReasoningStep,
    ReasoningConclusion,
)
from memory.text import tokenize
from intelligence.research_analysis import ResearchAnalyzer
from intelligence.logical_inference import LogicalInferenceEngine
from intelligence.reasoning_context import ReasoningContextBuilder


class ReasoningEngine:
    def __init__(self, research_analyzer=None):
        self.inference_engine = LogicalInferenceEngine()
        self.context_builder = ReasoningContextBuilder()
        self.research_analyzer = (
            research_analyzer
            if research_analyzer is not None
            else ResearchAnalyzer()
        )

    def reason_with_rag(
        self, problem, rag_engine, limit=5, research_report=None
    ):
        if not isinstance(problem, ReasoningProblem):
            raise TypeError("Expected a ReasoningProblem.")
        if not callable(getattr(rag_engine, "retrieve", None)):
            raise TypeError("RAG engine must provide retrieve().")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("Limit must be a positive integer.")

        results = rag_engine.retrieve(problem.question, limit=limit)
        evidence = self.context_builder.build(results)

        return self.reason(
            problem,
            evidence,
            research_report=research_report,
        )

    def reason(self, problem, evidence, research_report=None):
        if not isinstance(problem, ReasoningProblem):
            raise TypeError("Expected a ReasoningProblem.")

        evidence = tuple(evidence)
        conflicts = ()
        if research_report is not None:
            analysis = self.research_analyzer.analyze(
                research_report
            )
            conflicts = analysis.contradictions

        if not all(
            isinstance(item, ReasoningEvidence)
            for item in evidence
        ):
            raise TypeError("Invalid reasoning evidence.")

        inferences = self.inference_engine.infer(evidence)
        inferred_evidence = tuple(
            ReasoningEvidence(
                item.conclusion,
                evidence_type="inference",
                source="logical_inference",
                source_id="inference:" + str(index),
            )
            for index, item in enumerate(inferences)
        )
        evidence = evidence + inferred_evidence

        query = " ".join((
            problem.question,
            problem.objective,
            *problem.constraints,
        ))
        query_words = tokenize(query)

        relevant = []
        unrelated = []
        assumptions = []
        unknowns = []
        steps = []

        for index, item in enumerate(evidence):
            item_words = tokenize(item.text)
            overlap = query_words & item_words
            evidence_id = item.source_id or str(index)

            if overlap:
                relevant.append(item)
            else:
                unrelated.append(item)

            if overlap and item.evidence_type == "assumption":
                assumptions.append(item.text)

            if overlap and item.evidence_type == "unknown":
                unknowns.append(item.text)

            steps.append(ReasoningStep(
                operation="classify_evidence",
                explanation=(
                    f"Evidence {evidence_id}: "
                    f"{item.evidence_type}; "
                    f"{len(overlap)} matching terms."
                ),
                evidence_ids=(evidence_id,),
            ))

        relevant_facts = tuple(
            item for item in relevant
            if item.evidence_type in {"fact", "inference"}
        )

        if not relevant_facts and relevant:
            conclusion_text = (
                "Relevant retrieved information is available, "
                "but it has not been independently verified."
            )
            uncertainty = "high"
        elif not relevant_facts:
            conclusion_text = (
                "Insufficient relevant information "
                "to reach a conclusion."
            )
            uncertainty = "high"
        elif assumptions or unknowns:
            conclusion_text = (
                "Relevant information is available, "
                "but assumptions or unknowns remain."
            )
            uncertainty = "moderate"
        else:
            conclusion_text = (
                "Relevant information is available. "
                "Further evaluation may be needed."
            )
            uncertainty = "limited"

        for index, inference in enumerate(inferences):
            steps.append(ReasoningStep(
                operation="logical_inference",
                explanation=(
                    f"Inferred: {inference.conclusion} "
                    f"using {inference.rule}."
                ),
                evidence_ids=inference.premise_ids,
            ))

        steps.append(ReasoningStep(
            operation="evaluate_evidence",
            explanation=(
                f"{len(relevant)} relevant and "
                f"{len(unrelated)} unrelated items identified."
            ),
            evidence_ids=tuple(
                item.source_id or str(index)
                for index, item in enumerate(evidence)
                if item in relevant
            ),
        ))

        rationale = (
            f"Analyzed {len(evidence)} evidence items. "
            f"Relevant facts and inferences: {len(relevant_facts)}. "
            f"Assumptions: {len(assumptions)}. "
            f"Unknowns: {len(unknowns)}. "
            "Relevance is based on lexical overlap, "
            "not proof of truth."
        )

        return ReasoningConclusion(
            text=conclusion_text,
            rationale=rationale,
            uncertainty=uncertainty,
            assumptions=tuple(assumptions),
            unknowns=tuple(unknowns),
            steps=tuple(steps),
            relevant_evidence=tuple(relevant),
            unrelated_evidence=tuple(unrelated),
            conflicts=tuple(conflicts),
        )
