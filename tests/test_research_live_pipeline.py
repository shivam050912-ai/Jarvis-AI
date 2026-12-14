"""End-to-end synthetic web-research regressions for known live failures."""
import tempfile
import unittest
from pathlib import Path

from core.brain import JARVISBrain
from intelligence.document_store import DocumentStore
from intelligence.ingestion import DocumentIngestion
from intelligence.research_engine import DeepResearchEngine
from tools.search.base import SearchConnector, SearchResult
from tools.search.extractor import ExtractionResult
from tools.search.manager import SearchManager
from tools.search.quality import SearchQuality


class _SingleResultConnector(SearchConnector):
    name = "synthetic"

    def __init__(self, result):
        self.result = result
        self.queries = []

    def search(self, query):
        self.queries.append(query)
        return [self.result]


class _FixedExtractor:
    def __init__(self, title, body):
        self.title = title
        self.body = body

    def extract(self, url):
        return ExtractionResult(
            url=url,
            title=self.title,
            description="",
            text=self.body,
            content_type="text/html",
            canonical_url=url,
            blocks=(),
        )


class ResearchLivePipelineRegressionTests(unittest.TestCase):
    def _run_query(self, query, result, page_title, page_body):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "jarvis-test.sqlite3"
            connector = _SingleResultConnector(result)
            manager = SearchManager(quality=SearchQuality())
            manager.register(connector)
            ingestion = DocumentIngestion(
                extractor=_FixedExtractor(page_title, page_body),
                store=DocumentStore(db_path),
            )
            engine = DeepResearchEngine(
                search_manager=manager,
                ingestion=ingestion,
                max_pages=3,
            )
            brain = JARVISBrain(
                db_path=db_path,
                research_engine=engine,
                auto_research=True,
                wikipedia_db_path=Path(directory) / "not-present.sqlite",
            )
            intent, answer = brain.process(query)
            return intent, answer, connector.queries

    def test_photosynthesis_online_uses_definition_not_incidental_mid_article_sentence(self):
        result = SearchResult(
            "Photosynthesis",
            "https://example.test/photosynthesis",
            "Photosynthesis is the process by which green plants convert light energy into chemical energy.",
            "synthetic",
        )
        intent, answer, _queries = self._run_query(
            "what is photosynthesis:online",
            result,
            "Photosynthesis",
            "Embedded within the stroma are stacks of thylakoids (grana), which are the site of photosynthesis.",
        )
        self.assertEqual(intent, "question")
        self.assertIn(
            "Photosynthesis is the process by which green plants convert light energy into chemical energy.",
            answer,
        )
        self.assertNotIn("Embedded within the stroma", answer)

    def test_misspelled_albert_einstein_question_uses_biography_search_and_identification(self):
        result = SearchResult(
            "Albert Einstein - Biography",
            "https://example.test/einstein",
            "Albert Einstein was a theoretical physicist who developed the theory of relativity.",
            "synthetic",
        )
        intent, answer, queries = self._run_query(
            "who was albert einatein:online",
            result,
            "Albert Einstein - Biography",
            "Einstein worked on the theory of relativity.",
        )
        self.assertEqual(intent, "question")
        self.assertIn(
            "Albert Einstein was a theoretical physicist",
            answer,
        )
        self.assertTrue(any("einatein" in query for query in queries))


if __name__ == "__main__":
    unittest.main()
