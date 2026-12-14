import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from tools.search.crossref import CrossrefConnector


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self.data


class FakeCrossrefSession:
    def __init__(self):
        self.calls = []

    def get(self, url, params, headers, timeout):
        self.calls.append((url, dict(params), dict(headers), timeout))
        return FakeResponse({"message": {"items": [{
            "DOI": "10.1000/climate.2025",
            "title": ["Climate change adaptation in coastal cities"],
            "author": [{"given": "Ada", "family": "Researcher"}],
            "container-title": ["Journal of Climate Studies"],
            "publisher": "Example Publisher",
            "type": "journal-article",
            "published": {"date-parts": [[2025, 4, 1]]},
            "abstract": "This copyrighted abstract must never be stored.",
        }]}})


class CrossrefConnectorTests(unittest.TestCase):
    def test_search_returns_scholarly_result_and_caches_metadata_without_abstract(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "knowledge.db"
            session = FakeCrossrefSession()
            connector = CrossrefConnector(session=session, cache_path=path)
            results = connector.search("climate change adaptation")

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].source, "crossref")
            self.assertIn("Climate change adaptation", results[0].title)
            self.assertEqual(results[0].url, "https://doi.org/10.1000/climate.2025")
            self.assertIn("Ada Researcher", results[0].snippet)
            self.assertNotIn("abstract", session.calls[0][1]["select"].casefold())

            with closing(sqlite3.connect(path)) as db:
                row = db.execute(
                    "SELECT title, authors, publication_year FROM crossref_records"
                ).fetchone()
                columns = {
                    item[1] for item in db.execute("PRAGMA table_info(crossref_records)")
                }
            self.assertEqual(row, (
                "Climate change adaptation in coastal cities",
                "Ada Researcher",
                "2025",
            ))
            self.assertNotIn("abstract", columns)

    def test_empty_query_does_not_make_a_request(self):
        session = FakeCrossrefSession()
        connector = CrossrefConnector(session=session)
        self.assertEqual(connector.search("  "), [])
        self.assertEqual(session.calls, [])


if __name__ == "__main__":
    unittest.main()
