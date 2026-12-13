import unittest
import tempfile
from pathlib import Path

from intelligence.reasoning_context import ReasoningContextBuilder
from intelligence.reasoning import ReasoningEngine
from intelligence.reasoning_models import ReasoningProblem
from intelligence.rag import RAGEngine
from intelligence.knowledge import KnowledgeBase
from intelligence.document_store import DocumentStore
from memory.stack import StackMemory


class ReasoningContextTests(unittest.TestCase):
    def setUp(self):
        self.builder = ReasoningContextBuilder()

    def test_converts_all_three_sources(self):
        results = [
            {
                "source": "knowledge",
                "item": {"id": 1, "topic": "Python",
                         "summary": "A programming language."},
                "score": 0.9,
            },
            {
                "source": "stack",
                "item": {"id": 2, "topic": "Project",
                         "content": "My Python project."},
                "score": 0.8,
            },
            {
                "source": "document",
                "item": {"document_id": 3, "chunk_index": 4,
                         "text": "Python variables store values.",
                         "source_url": "https://example.com/python"},
                "score": 0.7,
            },
        ]

        evidence = self.builder.build(results)

        self.assertEqual(len(evidence), 3)
        self.assertTrue(all(
            item.evidence_type == "retrieved" for item in evidence
        ))
        self.assertEqual(
            [item.relevance_score for item in evidence],
            [0.9, 0.8, 0.7],
        )
        self.assertEqual(evidence[0].source_id, "knowledge:1")
        self.assertEqual(evidence[1].source_id, "stack:2")
        self.assertEqual(
            evidence[2].source_id, "document:3:chunk:4"
        )
        self.assertEqual(
            evidence[2].source, "https://example.com/python"
        )

    def test_real_rag_content_reaches_reasoning_as_retrieved(self):
        with tempfile.TemporaryDirectory() as folder:
            db_path = Path(folder) / "test.db"
            knowledge = KnowledgeBase(db_path)
            memory = StackMemory(db_path)
            documents = DocumentStore(db_path)

            knowledge.save(
                "Python AI",
                "Python is used in artificial intelligence development."
            )

            rag = RAGEngine(memory, knowledge, documents)
            engine = ReasoningEngine()

            result = engine.reason_with_rag(
                ReasoningProblem("Python AI development"),
                rag,
            )

            self.assertTrue(result.relevant_evidence)
            self.assertTrue(all(
                item.evidence_type == "retrieved"
                for item in result.relevant_evidence
            ))
            self.assertIn("not been independently verified", result.text)

    def test_skips_malformed_results(self):
        results = [
            None,
            {"source": "unknown", "item": {}, "score": 0.8},
            {"source": "knowledge", "item": {}, "score": 1.5},
            {"source": "stack", "item": {"topic": "Python"}},
            {
                "source": "document",
                "item": {"text": "Valid text"},
                "score": 0.8,
            },
        ]

        evidence = self.builder.build(results)

        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0].text, "Valid text")


if __name__ == "__main__":
    unittest.main()
