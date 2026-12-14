import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from memory.wikipedia_memory import WikipediaMemory

class WikipediaMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "wiki.db"
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                db.execute("CREATE VIRTUAL TABLE wiki USING fts5(title, body)")
                db.execute("INSERT INTO wiki(title, body) VALUES (?, ?)", ("Plant community", 'A plant community sometimes uses the word photosynthesis in a quoted example.'))
                db.execute("INSERT INTO wiki(title, body) VALUES (?, ?)", ("Photosynthesize", "#redirect [photosynthesis]"))
                db.execute("INSERT INTO wiki(title, body) VALUES (?, ?)", ("Photosynthesis", "Photosynthesis is a process in which green plants make their own food from sunlight. It uses water and carbon dioxide to produce sugar and oxygen."))
                db.execute("INSERT INTO wiki(title, body) VALUES (?, ?)", ("Quantum computer", "A quantum computer uses quantum bits called qubits to process information."))
                db.execute("INSERT INTO wiki(title, body) VALUES (?, ?)", ("List of state and union territory capitals in India", "India has states and union territories, each with administrative capitals."))
                db.execute("INSERT INTO wiki(title, body) VALUES (?, ?)", ("Sexual reproduction", "Sexual reproduction occurs when sperm fertilizes an egg."))
                db.execute("INSERT INTO wiki(title, body) VALUES (?, ?)", ("Asexual reproduction", "Asexual reproduction is a form of reproduction involving one parent and no fusion of gametes."))
        self.retriever = WikipediaMemory(self.path)

    def tearDown(self):
        self.retriever.close()
        self.temp.cleanup()

    def test_exact_title_ranks_first_and_redirect_is_excluded(self):
        results = self.retriever.search("photosynthesis")
        self.assertEqual(results[0].title, "Photosynthesis")
        self.assertNotIn("Photosynthesize", [x.title for x in results])

    def test_asexual_query_does_not_return_sexual_reproduction(self):
        results = self.retriever.search("asexual reproduction")
        self.assertTrue(results)
        self.assertEqual(results[0].title, "Asexual reproduction")
        self.assertNotIn("Sexual reproduction", [item.title for item in results])

    def test_national_capital_query_rejects_subnational_capital_list(self):
        self.assertEqual(self.retriever.search("capital of India"), [])

    def test_quantum_computing_finds_quantum_computer(self):
        results = self.retriever.search("quantum computing")
        self.assertEqual(results[0].title, "Quantum computer")

    def test_prefix_retry_recovers_common_topic_typo(self):
        results = self.retriever.search("photosynthesia")
        self.assertTrue(results)
        self.assertEqual(results[0].title, "Photosynthesis")

    def test_extracts_short_grounded_answer(self):
        article = self.retriever.search("photosynthesis")[0]
        answer = self.retriever.answer(article, "what is photosynthesis")
        self.assertIn("green plants", answer)
        self.assertLess(len(answer), 700)

    def test_typo_retrieval_also_extracts_the_matching_article_answer(self):
        article = self.retriever.search("photosynthesia")[0]
        answer = self.retriever.answer(article, "what is photosynthesia")
        self.assertIn("green plants", answer)
        self.assertIn("sunlight", answer)

    def test_search_includes_local_crossref_bibliographic_records(self):
        from memory.crossref_cache import store_crossref_records
        store_crossref_records([{
            "DOI": "10.1000/climate.2025",
            "title": ["Climate change adaptation in coastal cities"],
            "author": [{"given": "Ada", "family": "Researcher"}],
            "container-title": ["Journal of Climate Studies"],
            "publisher": "Example Publisher",
            "type": "journal-article",
            "published": {"date-parts": [[2025, 4, 1]]},
        }], db_path=self.path)
        results = self.retriever.search("climate change adaptation")
        self.assertTrue(results)
        self.assertEqual(results[0].source, "crossref")
        self.assertIn("Ada Researcher", results[0].body)
        self.assertIn("2025", results[0].body)
        answer = self.retriever.answer(results[0], "climate change adaptation")
        self.assertIn("Scholarly record", answer)
        self.assertNotIn("abstract", answer.casefold())

    def test_search_includes_local_wikidata_records(self):
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                db.execute("""
                    CREATE VIRTUAL TABLE wikidata_search USING fts5(
                        qid UNINDEXED, label, description, aliases
                    )
                """)
                db.execute(
                    "INSERT INTO wikidata_search(qid, label, description, aliases) VALUES (?, ?, ?, ?)",
                    ("Q7259", "Ada Lovelace", "English mathematician and writer", "Augusta Ada King"),
                )
        results = self.retriever.search("Ada Lovelace")
        self.assertTrue(results)
        self.assertEqual(results[0].title, "Ada Lovelace")
        self.assertEqual(results[0].source, "wikidata")
        self.assertIn("mathematician", results[0].body)

    def test_default_wikipedia_cache_is_not_the_legacy_seia_database(self):
        from memory.wikipedia_memory import DEFAULT_WIKIPEDIA_DB, LEGACY_WIKIPEDIA_DB
        self.assertNotEqual(DEFAULT_WIKIPEDIA_DB, LEGACY_WIKIPEDIA_DB)
        self.assertNotIn("/SEIA/database/seia.db", str(DEFAULT_WIKIPEDIA_DB))

    def test_default_retrieval_searches_legacy_database_read_only_as_fallback(self):
        import os
        from unittest.mock import patch
        from memory import wikipedia_memory as wikipedia_module
        legacy_path = self.path.parent / "legacy.db"
        with closing(sqlite3.connect(legacy_path)) as db:
            with db:
                db.execute("CREATE VIRTUAL TABLE wiki USING fts5(title, body)")
                db.execute(
                    "INSERT INTO wiki(title, body) VALUES (?, ?)",
                    ("Quantum computer", "Older legacy text describes a quantum computer using qubits."),
                )
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                db.execute(
                    "INSERT INTO wiki(title, body) VALUES (?, ?)",
                    ("Quantum computer", "Updated overlay text describes a quantum computer using quantum bits."),
                )
        with patch.object(wikipedia_module, "DEFAULT_WIKIPEDIA_DB", self.path), \
                patch.object(wikipedia_module, "LEGACY_WIKIPEDIA_DB", legacy_path), \
                patch.dict(os.environ, {"JARVIS_WIKIPEDIA_DB_PATH": "", "JARVIS_KNOWLEDGE_DB_PATH": ""}, clear=False):
            retriever = WikipediaMemory()
        try:
            results = retriever.search("quantum computer")
            self.assertEqual(len([item for item in results if item.title == "Quantum computer"]), 1)
            self.assertIn("Updated overlay", results[0].body)
        finally:
            retriever.close()

    def test_default_retrieval_uses_legacy_when_new_cache_does_not_exist(self):
        import os
        from unittest.mock import patch
        from memory import wikipedia_memory as wikipedia_module
        legacy_path = self.path.parent / "legacy_only.db"
        with closing(sqlite3.connect(legacy_path)) as db:
            with db:
                db.execute("CREATE VIRTUAL TABLE wiki USING fts5(title, body)")
                db.execute(
                    "INSERT INTO wiki(title, body) VALUES (?, ?)",
                    ("Photosynthesis", "Photosynthesis is how green plants use sunlight to make sugar and oxygen."),
                )
        missing_cache = self.path.parent / "not_created_yet.db"
        with patch.object(wikipedia_module, "DEFAULT_WIKIPEDIA_DB", missing_cache), \
                patch.object(wikipedia_module, "LEGACY_WIKIPEDIA_DB", legacy_path), \
                patch.dict(os.environ, {"JARVIS_WIKIPEDIA_DB_PATH": "", "JARVIS_KNOWLEDGE_DB_PATH": ""}, clear=False):
            retriever = WikipediaMemory()
        try:
            results = retriever.search("photosynthesis")
            self.assertTrue(results)
            self.assertEqual(results[0].title, "Photosynthesis")
            self.assertFalse(missing_cache.exists())
        finally:
            retriever.close()

    def test_cached_miss_is_invalidated_after_database_changes(self):
        self.assertEqual(self.retriever.search("cellular respiration"), [])
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                db.execute(
                    "INSERT INTO wiki(title, body) VALUES (?, ?)",
                    ("Cellular respiration", "Cellular respiration releases energy from glucose in living cells."),
                )
        results = self.retriever.search("cellular respiration")
        self.assertTrue(results)
        self.assertEqual(results[0].title, "Cellular respiration")

    def test_missing_database_is_safe(self):
        self.assertEqual(WikipediaMemory(self.path.parent / "missing.db").search("photosynthesis"), [])

    def test_query_is_parameterized_and_operator_safe(self):
        self.assertEqual(self.retriever.search('" OR *'), [])

    def test_repeated_query_uses_cache(self):
        from unittest.mock import patch
        with patch.object(self.retriever, "_search_uncached", wraps=self.retriever._search_uncached) as search:
            first = self.retriever.search("photosynthesis")
            second = self.retriever.search("photosynthesis")
        self.assertEqual(first, second)
        search.assert_called_once()

    def test_close_releases_read_only_connection(self):
        self.retriever.search("photosynthesis")
        self.assertIsNotNone(self.retriever._connection)
        self.retriever.close()
        self.assertIsNone(self.retriever._connection)

    def test_database_is_read_only(self):
        before = self.path.read_bytes()
        self.retriever.search("photosynthesis")
        self.assertEqual(before, self.path.read_bytes())

    def test_test_mode_disables_implicit_real_database(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {"JARVIS_DISABLE_WIKIPEDIA": "1"}):
            retriever = WikipediaMemory()
            self.assertEqual(retriever.search("photosynthesis"), [])

if __name__ == "__main__":
    unittest.main()
