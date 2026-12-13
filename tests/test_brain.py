import unittest
from unittest.mock import Mock, patch

from core.brain import JARVISBrain
from intelligence.decision_engine import (
    DecisionAlternative, DecisionCriterion,
)


class BrainIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.patches = [
            patch("core.brain.StackMemory"),
            patch("core.brain.KnowledgeBase"),
            patch("core.brain.Conversation"),
            patch("core.brain.LearningSession"),
            patch("core.brain.OfflineRetriever"),
            patch("core.brain.DocumentStore"),
            patch("core.brain.RAGEngine"),
            patch("core.brain.ReasoningEngine"),
        ]
        self.mocks = [p.start() for p in self.patches]

        self.addCleanup(self.stop_patches)

        self.brain = JARVISBrain()
        self.brain.learning.active = False
        self.brain.retrieval.retrieve.return_value = None
        self.brain.rag.build_context.return_value = {
            "result_count": 0,
            "context": "",
            "sources": [],
        }
        self.brain.rag.retrieve.return_value = []
        self.brain.conversation.respond.return_value = "Fallback response"

    def test_brain_exposes_decision_engine(self):
        result = self.brain.compare_alternatives(
            [
                DecisionAlternative("A", {"quality": 9}),
                DecisionAlternative("B", {"quality": 6}),
            ],
            [DecisionCriterion("quality")],
        )
        self.assertEqual(result.winner, "A")

    def stop_patches(self):
        for p in reversed(self.patches):
            p.stop()

    def test_recall_uses_extracted_topic(self):
        intent, answer = self.brain.process("Recall CSS")
        self.brain.retrieval.retrieve.assert_called_once_with("CSS")
        self.assertEqual(intent, "question")

    def test_knowledge_question_uses_topic(self):
        intent, answer = self.brain.process(
            "What do you know about Python?"
        )
        self.brain.retrieval.retrieve.assert_called_once_with("Python")
        self.assertEqual(intent, "question")

    def test_explain_more_uses_last_topic(self):
        self.brain.last_topic = "HTML div tag"
        intent, answer = self.brain.process("Explain more")
        self.brain.retrieval.retrieve.assert_called_once_with(
            "HTML div tag"
        )
        self.assertEqual(intent, "explain")


    def test_question_uses_rag_when_offline_retrieval_misses(self):
        evidence = Mock(
            text="Python variables store values.",
            source="https://example.com/python",
        )
        self.brain.reasoning.reason_with_rag.return_value = Mock(
            relevant_evidence=(evidence,),
            text="Relevant information is available.",
            uncertainty="high",
            rationale="Retrieved evidence is unverified.",
        )
        self.brain.rag.build_context.return_value = {
            "result_count": 1,
            "context": "[Source 1: document]\\nPython variables",
            "sources": [{
                "source": "document",
                "title": "Python Guide",
                "source_url": "https://example.com/python",
            }],
        }

        intent, answer = self.brain.process(
            "What do you know about Python?"
        )

        self.brain.rag.build_context.assert_called_once_with("Python")
        self.assertEqual(intent, "question")
        self.assertIn("not yet been independently verified", answer)
        self.assertIn("https://example.com/python", answer)
        self.assertIn("Reasoning conclusion:", answer)
        self.assertIn("Uncertainty: high", answer)
        self.brain.reasoning.reason_with_rag.assert_called_once()

    def test_explain_uses_rag_when_offline_retrieval_misses(self):
        evidence = Mock(
            text="Python is a programming language.",
            source="https://example.com/python",
        )
        self.brain.reasoning.reason_with_rag.return_value = Mock(
            relevant_evidence=(evidence,),
            text="Relevant information is available.",
            uncertainty="high",
            rationale="Retrieved evidence is unverified.",
        )
        self.brain.rag.build_context.return_value = {
            "result_count": 1,
            "context": "Python is a programming language.",
            "sources": [{
                "source": "document",
                "title": "Python Guide",
                "source_url": "https://example.com/python",
            }],
        }
        intent, answer = self.brain.process("Explain Python")
        self.brain.rag.build_context.assert_called_once_with("Python")
        self.assertEqual(intent, "explain")
        self.assertIn("Python Guide", answer)
        self.assertIn("not yet been independently verified", answer)
        self.assertIn("Reasoning conclusion:", answer)
        self.assertIn("Uncertainty: high", answer)
        self.brain.reasoning.reason_with_rag.assert_called_once()

    def test_rag_response_labels_each_source_correctly(self):
        self.brain.rag.build_context.return_value = {
            "result_count": 3,
            "context": "Combined stored context",
            "sources": [
                {"source": "document", "title": "Python Guide",
                 "source_url": "https://example.com/python"},
                {"source": "knowledge", "topic": "HTML div tag"},
                {"source": "stack", "topic": "Personal project"},
            ],
        }
        answer = self.brain._research_response("Python")
        self.assertIn("Research document (not yet been independently verified)", answer)
        self.assertIn("Knowledge Base: HTML div tag", answer)
        self.assertIn("Stack Memory: Personal project", answer)

    def test_existing_stack_retrieval_prevents_rag_fallback(self):
        self.brain.retrieval.retrieve.return_value = {
            "source": "stack",
            "item": {
                "topic": "Python",
                "content": "My personal Python project.",
            },
            "score": 1.0,
        }

        intent, answer = self.brain.process(
            "What do you know about Python?"
        )

        self.brain.rag.build_context.assert_not_called()
        self.assertEqual(intent, "question")
        self.assertIn("My personal Python project", answer)

    def test_explicit_research_command_uses_injected_engine(self):
        engine = Mock()
        engine.research.return_value = Mock(
            plan=Mock(strategy="single_question", questions=("What is Python?",)),
            sources=(),
            search_errors=(),
            rejected_results=(),
            searched_count=0,
            ingested_count=0,
        )
        self.brain.research_engine = engine

        intent, answer = self.brain.process("research What is Python?")

        engine.research.assert_called_once_with("What is Python?")
        self.assertEqual(intent, "research")
        self.assertIn("single_question", answer)

    def test_deep_research_report_includes_analysis(self):
        engine = Mock()
        engine.research.return_value = Mock(
            plan=Mock(
                strategy="broad_research",
                questions=("Research Python",),
                research_dimensions=(
                    "background and context",
                    "working principles",
                ),
                coverage_goals=(
                    "Establish background and context",
                    "Understand how the subject works",
                ),
            ),
            sources=(),
            search_errors=(),
            rejected_results=(),
            queries_attempted=1,
            search_result_count=2,
            pages_attempted=2,
            ingested_count=2,
            synthesis=Mock(
                overview="Processed 2 documents.",
                findings=(
                    ("Python stores values.", 2, "unknown"),
                ),
                conflicts=(
                    (
                        "Python is interpreted.",
                        "Python is not interpreted.",
                        "Explicit negation differs.",
                        "unknown",
                    ),
                ),
                verification_counts=(
                    ("INSUFFICIENT_EVIDENCE", 2),
                    ("SUPPORTED", 1),
                ),
                limitations=(
                    "Source independence is unknown.",
                    "Search coverage is not exhaustive.",
                ),
                evidence_findings=(
                    Mock(
                        kind="definition",
                        term="Python",
                        text="Python is a programming language.",
                        sections=(
                            (
                                "Introduction",
                                ("Overview", "Introduction"),
                            ),
                        ),
                        source_urls=(
                            "https://a.example/python",
                        ),
                        source_page_count=1,
                    ),
                ),
                omitted_evidence_count=0,
            ),
            analysis=Mock(
                candidate_count=4,
                unique_claim_count=3,
                repeated_claims=(
                    Mock(
                        text="Python is a programming language.",
                        source_page_count=2,
                        source_independence="unknown",
                        source_urls=(
                            "https://a.example/python",
                            "https://b.example/python",
                        ),
                    ),
                ),
                contradictions=(
                    Mock(
                        first_claim="Python is interpreted.",
                        second_claim="Python is not interpreted.",
                        first_source_urls=(
                            "https://a.example/python",
                        ),
                        second_source_urls=(
                            "https://b.example/python",
                        ),
                        rationale="Explicit negation differs.",
                        source_independence="unknown",
                    ),
                ),
            ),
        )
        self.brain.research_engine = engine

        answer = self.brain._run_deep_research(
            "What is Python?"
        )

        self.assertIn("Research dimensions:", answer)
        self.assertIn("background and context", answer)
        self.assertIn("Coverage goals:", answer)
        self.assertIn("Establish background and context", answer)
        self.assertIn("Evidence candidates extracted: 4", answer)
        self.assertIn("Unique exact claims: 3", answer)
        self.assertIn("Claims repeated across pages: 1", answer)
        self.assertIn(
            "source independence: unknown", answer
        )
        self.assertIn("https://a.example/python", answer)
        self.assertIn(
            "Potential contradictions detected: 1", answer
        )
        self.assertIn("Python is not interpreted.", answer)
        self.assertIn("Explicit negation differs.", answer)
        self.assertIn("https://b.example/python", answer)
        self.assertIn("Source independence: unknown", answer)
        self.assertIn("Potential conflict (not verified)", answer)
        self.assertIn("Research synthesis:", answer)
        self.assertIn("Processed 2 documents.", answer)
        self.assertIn("Evidence-based findings", answer)
        self.assertIn(
            "Python is a programming language.", answer
        )
        self.assertIn(
            "Evidence source: https://a.example/python", answer
        )
        self.assertIn(
            "Section: Introduction (Overview > Introduction)",
            answer,
        )
        self.assertIn("Synthesized repeated findings:", answer)
        self.assertIn("Verification status summary:", answer)
        self.assertIn("INSUFFICIENT_EVIDENCE: 2", answer)
        self.assertIn("Research limitations:", answer)
        self.assertIn("Search coverage is not exhaustive.", answer)

    def test_research_without_query_shows_help(self):
        intent, answer = self.brain.process("research")

        self.assertEqual(intent, "research_help")
        self.assertIn("research <topic or question>", answer)

    def test_ordinary_question_does_not_start_deep_research(self):
        self.brain.research_engine = Mock()

        intent, answer = self.brain.process("What is Python?")

        self.brain.research_engine.research.assert_not_called()
        self.assertEqual(intent, "question")

    def test_creator_command_is_preserved(self):
        intent, answer = self.brain.process("Who created you?")
        self.brain.retrieval.retrieve.assert_not_called()
        self.assertEqual(intent, "creator")

    def test_learning_command_is_preserved(self):
        self.brain.learning.start.return_value = "Learning started"
        intent, answer = self.brain.process("learn CSS")
        self.brain.learning.start.assert_called_once_with("CSS")
        self.assertEqual(intent, "learning")


if __name__ == "__main__":
    unittest.main()
