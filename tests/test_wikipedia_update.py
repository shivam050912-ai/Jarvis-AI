import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from tools.update_simple_wikipedia import (
    discover_new_articles,
    fetch_article_extracts,
    DEFAULT_DB,
    LEGACY_DB,
    update_database,
    _request_json,
)


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self.data


class FakeWikipediaSession:
    def __init__(self):
        self.calls = []

    def get(self, url, params, headers, timeout):
        self.calls.append(dict(params))
        if params.get("list") == "recentchanges":
            return FakeResponse({
                "query": {"recentchanges": [
                    {"type": "new", "ns": 0, "title": "New Article A"},
                    {"type": "new", "ns": 0, "title": "New Article B"},
                    {"type": "new", "ns": 0, "title": "Redirect Page", "redirect": ""},
                ]}
            })
        return FakeResponse({
            "query": {"pages": [
                {"title": "New Article A", "extract": "New Article A is a recently created encyclopedia article with useful information and enough text for indexing."},
                {"title": "New Article B", "extract": "New Article B describes a separate topic and contains enough plain text for the local search index."},
            ]}
        })


class WikipediaDatabaseUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "seia.db"
        with closing(sqlite3.connect(self.db_path)) as db:
            with db:
                db.execute("CREATE VIRTUAL TABLE wiki USING fts5(title, body)")
                db.execute("INSERT INTO wiki(title, body) VALUES (?, ?)", (
                    "Existing Article", "This article must remain available after incremental updates."
                ))

    def tearDown(self):
        self.temp.cleanup()

    def test_adds_recent_articles_and_creates_a_full_database_backup(self):
        session = FakeWikipediaSession()
        now = datetime(2026, 12, 14, 0, 0, tzinfo=timezone.utc)
        report = update_database(
            self.db_path, days=20, session=session, now=now
        )
        self.assertEqual(report.discovered, 2)
        self.assertEqual(report.downloaded, 2)
        self.assertEqual(report.added, 2)
        self.assertEqual(report.already_present, 0)
        self.assertTrue(Path(report.backup_path).is_file())
        self.assertIn("2026-11-24T00:00:00Z", report.end_utc)
        with closing(sqlite3.connect(self.db_path)) as db:
            titles = {row[0] for row in db.execute("SELECT title FROM wiki")}
            self.assertEqual(titles, {
                "Existing Article", "New Article A", "New Article B"
            })
        with closing(sqlite3.connect(report.backup_path)) as backup:
            titles = {row[0] for row in backup.execute("SELECT title FROM wiki")}
            self.assertEqual(titles, {"Existing Article"})

    def test_updates_existing_article_after_recent_edit(self):
        class EditAndWikidataSession:
            def __init__(self):
                self.calls = []

            def get(self, url, params, headers, timeout):
                self.calls.append((url, dict(params)))
                if params.get("list") == "recentchanges":
                    return FakeResponse({
                        "query": {"recentchanges": [
                            {"type": "edit", "ns": 0, "title": "Existing Article"}
                        ]}
                    })
                if url == "https://www.wikidata.org/w/api.php":
                    return FakeResponse({
                        "entities": {
                            "Q42": {
                                "id": "Q42",
                                "modified": "2026-12-14T00:00:00Z",
                                "labels": {"en": {"value": "Douglas Adams"}},
                                "descriptions": {"en": {"value": "English writer and humorist"}},
                                "aliases": {"en": [{"value": "Douglas Noël Adams"}]},
                            }
                        }
                    })
                return FakeResponse({
                    "query": {"pages": [{
                        "title": "Existing Article",
                        "extract": "The refreshed article now contains a new and longer summary that replaces the older cached description.",
                        "pageprops": {"wikibase_item": "Q42"},
                    }]}
                })

        session = EditAndWikidataSession()
        report = update_database(
            self.db_path, session=session,
            now=datetime(2026, 12, 14, tzinfo=timezone.utc),
        )
        self.assertEqual(report.discovered, 1)
        self.assertEqual(report.updated, 1)
        self.assertEqual(report.added, 0)
        self.assertEqual(report.wikidata_added, 1)
        with closing(sqlite3.connect(self.db_path)) as db:
            body = db.execute(
                "SELECT body FROM wiki WHERE title = ?", ("Existing Article",)
            ).fetchone()[0]
            entity = db.execute(
                "SELECT label, description, license FROM wikidata_entities WHERE qid = 'Q42'"
            ).fetchone()
        self.assertIn("refreshed article", body)
        self.assertEqual(entity, (
            "Douglas Adams", "English writer and humorist", "CC0 1.0"
        ))

    def test_five_day_update_refreshes_stale_crossref_metadata(self):
        with closing(sqlite3.connect(self.db_path)) as db:
            with db:
                db.execute("""
                    CREATE TABLE crossref_records (
                        doi TEXT PRIMARY KEY, title TEXT NOT NULL,
                        authors TEXT NOT NULL DEFAULT '',
                        container_title TEXT NOT NULL DEFAULT '',
                        publisher TEXT NOT NULL DEFAULT '', work_type TEXT NOT NULL DEFAULT '',
                        publication_year TEXT NOT NULL DEFAULT '', source_url TEXT NOT NULL,
                        fetched_utc TEXT NOT NULL, license TEXT NOT NULL DEFAULT ''
                    )
                """)
                db.execute("""
                    INSERT INTO crossref_records(doi, title, source_url, fetched_utc)
                    VALUES (?, ?, ?, ?)
                """, (
                    "10.1000/climate.2025", "Old title",
                    "https://doi.org/10.1000/climate.2025", "2026-12-01T00:00:00Z",
                ))

        class MultiSourceSession(FakeWikipediaSession):
            def get(self, url, params, headers, timeout):
                if url == "https://api.crossref.org/works":
                    self.calls.append(dict(params))
                    return FakeResponse({"message": {"items": [{
                        "DOI": "10.1000/climate.2025",
                        "title": ["Updated climate research title"],
                        "author": [{"given": "Ada", "family": "Researcher"}],
                        "container-title": ["Climate Journal"],
                        "publisher": "Example Publisher",
                        "type": "journal-article",
                        "published": {"date-parts": [[2025]]},
                    }]}})
                return super().get(url, params, headers, timeout)

        session = MultiSourceSession()
        report = update_database(
            self.db_path, session=session,
            now=datetime(2026, 12, 14, tzinfo=timezone.utc),
        )
        self.assertEqual(report.crossref_updated, 1)
        with closing(sqlite3.connect(self.db_path)) as db:
            row = db.execute(
                "SELECT title, authors, fetched_utc FROM crossref_records WHERE doi = ?",
                ("10.1000/climate.2025",),
            ).fetchone()
        self.assertEqual(row[0], "Updated climate research title")
        self.assertEqual(row[1], "Ada Researcher")
        self.assertEqual(row[2], "2026-12-14T00:00:00Z")

    def test_successful_api_scan_advances_cursor_when_a_page_is_unavailable(self):
        class PartialSession:
            def get(self, url, params, headers, timeout):
                if params.get("list") == "recentchanges":
                    return FakeResponse({"query": {"recentchanges": [
                        {"type": "new", "ns": 0, "title": "Unavailable Article"}
                    ]}})
                return FakeResponse({"query": {"pages": [
                    {"title": "Unavailable Article", "missing": True}
                ]}})

        now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        report = update_database(
            self.db_path, session=PartialSession(), now=now
        )
        self.assertEqual(report.skipped, 1)
        with closing(sqlite3.connect(self.db_path)) as db:
            cursor = db.execute(
                "SELECT value FROM jarvis_update_state WHERE key='last_success_utc'"
            ).fetchone()[0]
        self.assertEqual(cursor, "2026-12-14T00:00:00Z")

    def test_scheduled_window_starts_at_last_successful_refresh(self):
        first_time = datetime(2026, 12, 14, tzinfo=timezone.utc)
        first = update_database(
            self.db_path, session=FakeWikipediaSession(), now=first_time
        )
        self.assertEqual(first.end_utc, "2026-11-24T00:00:00Z")
        second_time = datetime(2026, 12, 19, tzinfo=timezone.utc)
        second = update_database(
            self.db_path, session=FakeWikipediaSession(), now=second_time
        )
        self.assertEqual(second.end_utc, "2026-12-14T00:00:00Z")

    def test_update_aborts_when_cursor_exceeds_recentchanges_retention(self):
        from tools.update_simple_wikipedia import _utc_timestamp
        with closing(sqlite3.connect(self.db_path)) as db:
            with db:
                db.execute("""
                    CREATE TABLE jarvis_update_state (
                        key TEXT PRIMARY KEY, value TEXT NOT NULL
                    )
                """)
                db.execute(
                    "INSERT INTO jarvis_update_state(key, value) VALUES (?, ?)",
                    ("last_success_utc", "2026-11-01T00:00:00Z"),
                )
        session = Mock()
        with self.assertRaisesRegex(RuntimeError, "more than 29 days old"):
            update_database(
                self.db_path, session=session,
                now=datetime(2026, 12, 14, tzinfo=timezone.utc),
            )
        session.get.assert_not_called()

    def test_refuses_to_write_legacy_seia_database(self):
        legacy = Path(self.temp.name) / "legacy-seia.db"
        with closing(sqlite3.connect(legacy)) as db:
            with db:
                db.execute("CREATE VIRTUAL TABLE wiki USING fts5(title, body)")
                db.execute(
                    "INSERT INTO wiki(title, body) VALUES (?, ?)",
                    ("Preserve me", "The legacy article must not be overwritten."),
                )
        before = legacy.read_bytes()
        with patch("tools.update_simple_wikipedia.LEGACY_DB", legacy):
            with self.assertRaisesRegex(ValueError, "Refusing to modify the legacy"):
                update_database(legacy, session=Mock())
        self.assertEqual(before, legacy.read_bytes())

    def test_wikidata_parser_skips_malformed_optional_records(self):
        from tools.update_simple_wikipedia import fetch_wikidata_entities

        class MalformedWikidataSession:
            def get(self, url, params, headers, timeout):
                return FakeResponse({"entities": {
                    "Q1": {"labels": None, "descriptions": None, "aliases": None},
                    "Q2": {
                        "labels": {"en": {"value": "Earth"}},
                        "descriptions": {"en": {"value": "The planet we live on"}},
                        "aliases": {"en": [{"value": "World"}]},
                    },
                }})

        entities = fetch_wikidata_entities(MalformedWikidataSession(), ("Q1", "Q2"))
        self.assertEqual(len(entities), 1)
        self.assertEqual(entities[0]["qid"], "Q2")

    def test_default_update_database_is_not_legacy_seia(self):
        self.assertNotEqual(DEFAULT_DB, LEGACY_DB)
        self.assertNotIn("/SEIA/database/seia.db", str(DEFAULT_DB))

    def test_existing_articles_are_not_duplicated(self):
        session = FakeWikipediaSession()
        with closing(sqlite3.connect(self.db_path)) as db:
            with db:
                db.execute("INSERT INTO wiki(title, body) VALUES (?, ?)", (
                    "New Article A", "An earlier copy already in the local database."
                ))
        report = update_database(
            self.db_path, session=session,
            now=datetime(2026, 12, 14, tzinfo=timezone.utc),
        )
        self.assertEqual(report.added, 1)
        self.assertEqual(report.already_present, 1)
        with closing(sqlite3.connect(self.db_path)) as db:
            count = db.execute(
                "SELECT count(*) FROM wiki WHERE title = ?", ("New Article A",)
            ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_dry_run_does_not_write_or_create_backup(self):
        session = FakeWikipediaSession()
        before = self.db_path.read_bytes()
        report = update_database(
            self.db_path, session=session, dry_run=True,
            now=datetime(2026, 12, 14, tzinfo=timezone.utc),
        )
        self.assertEqual(report.discovered, 2)
        self.assertEqual(report.downloaded, 2)
        self.assertEqual(report.added, 0)
        self.assertEqual(report.backup_path, "")
        self.assertEqual(before, self.db_path.read_bytes())

    def test_refuses_unknown_database_schema_before_network_access(self):
        bad = Path(self.temp.name) / "wrong.db"
        with closing(sqlite3.connect(bad)) as db:
            with db:
                db.execute("CREATE TABLE something_else (title TEXT, body TEXT)")
        session = Mock()
        with self.assertRaisesRegex(RuntimeError, "expected FTS5 table"):
            update_database(bad, session=session)
        session.get.assert_not_called()

    def test_recent_changes_pagination_uses_complete_continue_object(self):
        class PagedSession:
            def __init__(self):
                self.calls = []

            def get(self, url, params, headers, timeout):
                self.calls.append(dict(params))
                if len(self.calls) == 1:
                    return FakeResponse({
                        "query": {"recentchanges": [
                            {"type": "new", "ns": 0, "title": "First"}
                        ]},
                        "continue": {"rccontinue": "cursor", "continue": "-||"},
                    })
                return FakeResponse({
                    "query": {"recentchanges": [
                        {"type": "new", "ns": 0, "title": "Second"}
                    ]}
                })

        client = PagedSession()
        titles = discover_new_articles(
            client, "2026-12-14T00:00:00Z", "2026-11-24T00:00:00Z"
        )
        self.assertEqual(titles, ("First", "Second"))
        self.assertEqual(client.calls[1]["rccontinue"], "cursor")
        self.assertEqual(client.calls[1]["continue"], "-||")

    def test_rate_limit_retry_honours_retry_after_header(self):
        class RateLimitedResponse:
            status_code = 429
            headers = {"Retry-After": "3"}

            def raise_for_status(self):
                error = requests.HTTPError("429 Too Many Requests")
                error.response = self
                raise error

        class RecoveringSession:
            def __init__(self):
                self.calls = 0

            def get(self, *args, **kwargs):
                self.calls += 1
                if self.calls == 1:
                    return RateLimitedResponse()
                return FakeResponse({"query": {"pages": []}})

        session = RecoveringSession()
        with patch("tools.update_simple_wikipedia.time.sleep") as sleep:
            result = _request_json(session, {"action": "query"})
        self.assertEqual(result, {"query": {"pages": []}})
        self.assertEqual(session.calls, 2)
        self.assertIn(3.0, [call.args[0] for call in sleep.call_args_list])

    def test_repeated_rate_limit_fails_with_safe_no_write_message(self):
        class RateLimitedResponse:
            status_code = 429
            headers = {}

            def raise_for_status(self):
                error = requests.HTTPError("429 Too Many Requests")
                error.response = self
                raise error

        class AlwaysLimitedSession:
            def get(self, *args, **kwargs):
                return RateLimitedResponse()

        with patch("tools.update_simple_wikipedia.time.sleep") as sleep:
            with self.assertRaisesRegex(RuntimeError, "No local database changes were made"):
                _request_json(AlwaysLimitedSession(), {"action": "query"}, attempts=3)
        delays = [call.args[0] for call in sleep.call_args_list]
        self.assertIn(5.0, delays)
        self.assertIn(10.0, delays)

    def test_extract_requests_use_small_batches(self):
        class BatchSession:
            def __init__(self):
                self.batch_sizes = []

            def get(self, url, params, headers, timeout):
                titles = params.get("titles", "").split("|")
                self.batch_sizes.append(len(titles))
                return FakeResponse({"query": {"pages": []}})

        session = BatchSession()
        with patch("tools.update_simple_wikipedia.time.sleep"):
            fetch_article_extracts(session, tuple(f"Article {i}" for i in range(12)))
        self.assertEqual(session.batch_sizes, [5, 5, 2])


if __name__ == "__main__":
    unittest.main()
