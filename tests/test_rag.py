import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from intelligence.chunking import DocumentChunk
from intelligence.document_store import DocumentStore
from intelligence.rag import RAGEngine
from intelligence.pipeline import DocumentPipeline
from intelligence.documents import DocumentBlock
from memory.stack import StackMemory
from intelligence.knowledge import KnowledgeBase


class RAGEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        db_path = Path(self.temp.name) / "test.db"

        self.memory = StackMemory(db_path)
        self.knowledge = KnowledgeBase(db_path)
        self.documents = DocumentStore(db_path)

        self.rag = RAGEngine(
            self.memory,
            self.knowledge,
            self.documents,
        )

    def tearDown(self):
        self.temp.cleanup()

    def add_document(self, text):
        extraction = SimpleNamespace(
            url="https://example.com/python",
            title="Python Guide",
            description="Python programming guide",
            canonical_url="https://example.com/python",
            blocks=(
                DocumentBlock("heading", "Python Variables", 1),
                DocumentBlock("paragraph", text),
            ),
        )
        result = DocumentPipeline().process(extraction)
        self.documents.save(result)

    def test_public_retrieval_can_exclude_stack_memory(self):
        self.memory.teach("Python project", "My personal JARVIS project notes.")
        results = self.rag.retrieve("Python project", include_stack=False)
        self.assertFalse(any(item["source"] == "stack" for item in results))

    def test_build_context_passes_stack_policy_to_retrieval(self):
        self.rag.retrieve = Mock(return_value=[])
        self.rag.build_context("Python", include_stack=False)
        self.rag.retrieve.assert_called_once_with(
            "Python", limit=5, include_stack=False
        )

    def test_retrieve_rejects_non_boolean_stack_policy(self):
        with self.assertRaises(TypeError):
            self.rag.retrieve("Python", include_stack="no")

    def test_filters_navigation_heading_lists(self):
        nav = "\n".join([
            "- JavaScript Important Keywords",
            "- JavaScript - this Keyword",
            "- JavaScript - void Keyword",
            "- JavaScript - new Keyword",
            "- JavaScript - var Keyword",
            "- JavaScript HTML DOM",
            "- JavaScript - DOM Methods and Properties",
        ])
        self.assertTrue(self.rag._is_navigation_chunk(nav))

    def test_retrieves_knowledge(self):
        self.knowledge.save(
            "Python",
            "Python is a programming language."
        )

        results = self.rag.retrieve("Python")

        self.assertEqual(results[0]["source"], "knowledge")

    def test_retrieves_stack(self):
        self.memory.teach(
            "Python project",
            "My personal Python project."
        )

        results = self.rag.retrieve("Python project")

        self.assertEqual(results[0]["source"], "stack")

    def test_retrieves_document_chunks(self):
        self.add_document(
            "Python variables store values in a program."
        )

        results = self.rag.retrieve("Python variables")

        self.assertEqual(results[0]["source"], "document")
        self.assertIn("variables", results[0]["item"]["text"])

    def test_combines_multiple_sources(self):
        self.knowledge.save(
            "Python",
            "Python is a programming language."
        )
        self.memory.teach(
            "Python project",
            "My Python project."
        )
        self.add_document(
            "Python variables store values."
        )

        results = self.rag.retrieve("Python")

        sources = {item["source"] for item in results}
        self.assertIn("knowledge", sources)
        self.assertIn("document", sources)

    def test_builds_context_with_document_provenance(self):
        self.add_document(
            "Python variables store values."
        )

        context = self.rag.build_context("Python variables")

        self.assertEqual(context["result_count"], 1)
        self.assertIn("Python variables", context["context"])
        self.assertEqual(
            context["sources"][0]["source_url"],
            "https://example.com/python"
        )

    def test_context_passages_keep_section_scoped_metadata(self):
        self.add_document("Python variables store values in a program.")
        context = self.rag.build_context("Python variables")

        passage = next(
            item for item in context["passages"]
            if item.get("source") == "document"
        )
        self.assertEqual(passage.get("section_title"), "Python Variables")
        self.assertEqual(passage.get("heading_path"), ("Python Variables",))

    def test_empty_context(self):
        context = self.rag.build_context("quantum astronomy")

        self.assertEqual(context["result_count"], 0)
        self.assertEqual(context["context"], "")
        self.assertEqual(context["sources"], [])


    def test_weak_partial_match_is_rejected(self):
        self.knowledge.save(
            "Python",
            "Python is a programming language."
        )

        results = self.rag.retrieve(
            "Python quantum astronomy"
        )

        self.assertEqual(results, [])

    def test_conversational_filler_does_not_retrieve_documents(self):
        self.add_document("Hello Seahorse is a Mexican alternative rock band.")
        self.assertEqual(self.rag.retrieve("hello"), [])
        self.assertEqual(self.rag.retrieve("hello jarvis"), [])

    def test_full_javascript_name_is_normalized_before_sql_candidate_search(self):
        extraction = SimpleNamespace(
            url="https://example.com/javascript-scope",
            title="JavaScript Lexical Scope",
            description="JavaScript scope guide",
            canonical_url="https://example.com/javascript-scope",
            blocks=(
                DocumentBlock("heading", "Lexical Scope", 1),
                DocumentBlock("paragraph", "Lexical scope controls which variables a JavaScript function can access."),
            ),
        )
        self.documents.save(DocumentPipeline().process(extraction))
        results = self.rag.retrieve("scope in JavaScript")
        self.assertTrue(results)
        self.assertEqual(results[0]["source"], "document")
        self.assertIn("Lexical scope", results[0]["item"]["text"])

    def test_question_framing_words_do_not_dilute_topic_match(self):
        words = self.rag._normalize_query_words(
            "What do you know about Python?"
        )
        self.assertEqual(words, {"python"})

    def test_invalid_limit(self):
        with self.assertRaises(ValueError):
            self.rag.retrieve("Python", limit=0)

    def test_invalid_query(self):
        with self.assertRaises(TypeError):
            self.rag.retrieve(None)


    def test_scores_use_normalized_query_coverage(self):
        words = {"python", "variables", "programming"}

        topic_score = self.rag._score_fields(
            words, "Python variables"
        )
        content_score = self.rag._score_fields(
            words, "Python variables programming"
        )

        self.assertAlmostEqual(topic_score, 2 / 3)
        self.assertEqual(content_score, 1.0)
        self.assertGreaterEqual(topic_score, 0.0)
        self.assertLessEqual(content_score, 1.0)

    def test_stack_content_contributes_to_relevance(self):
        item = {
            "topic": "Python",
            "content": "Variables store programming values",
        }

        score = self.rag._score_fields(
            {"variables", "programming"},
            item["topic"],
            item["content"],
        )

        self.assertEqual(score, 1.0)


if __name__ == "__main__":
    unittest.main()
