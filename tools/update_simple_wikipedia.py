"""Incrementally refresh JARVIS's private Wikipedia, Wikidata and Crossref cache.

The managed cache is separate from ~/SEIA and from JARVIS Stack Memory.  It
stores recent new/edited Simple English Wikipedia pages, linked Wikidata
entities and cached Crossref bibliographic records, preserving a last-success cursor.
"""
from dataclasses import dataclass
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import argparse
import os
import re
import sqlite3
import time
from email.utils import parsedate_to_datetime

import requests

from memory.crossref_cache import ensure_crossref_schema, normalize_crossref_item, upsert_crossref_records


DATA_ROOT = Path(
    os.environ.get("JARVIS_DATA_DIR")
    or (Path.home() / ".local" / "share" / "jarvis")
).expanduser()
_KNOWLEDGE_DB_OVERRIDE = (
    os.environ.get("JARVIS_KNOWLEDGE_DB_PATH")
    or os.environ.get("JARVIS_WIKIPEDIA_DB_PATH")
)
DEFAULT_DB = Path(
    _KNOWLEDGE_DB_OVERRIDE or (DATA_ROOT / "knowledge" / "knowledge.db")
).expanduser()
LEGACY_DB = Path.home() / "SEIA" / "database" / "seia.db"
API_URL = "https://simple.wikipedia.org/w/api.php"
WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"
USER_AGENT = (
    "JARVIS/0.1 (personal local knowledge-cache updater; "
    "https://www.mediawiki.org/wiki/API:Etiquette)"
)
BATCH_SIZE = 5
WIKIDATA_BATCH_SIZE = 20
WIKIDATA_REFRESH_LIMIT = 30
CROSSREF_REFRESH_LIMIT = 20
CROSSREF_API_URL = "https://api.crossref.org/works"
MIN_REQUEST_INTERVAL = 1.0
MAX_RETRY_DELAY = 120.0
MAX_ARTICLE_CHARS = 2_000_000


@dataclass(frozen=True)
class UpdateReport:
    days: int
    start_utc: str
    end_utc: str
    discovered: int = 0
    downloaded: int = 0
    added: int = 0
    already_present: int = 0
    skipped: int = 0
    backup_path: str = ""
    updated: int = 0
    wikidata_added: int = 0
    wikidata_updated: int = 0
    database_path: str = ""
    crossref_updated: int = 0
    crossref_error: str = ""

    @property
    def changed(self):
        return bool(
            self.added or self.updated or self.wikidata_added
            or self.wikidata_updated or self.crossref_updated
        )


def _utc_timestamp(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_timestamp(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _retry_after_seconds(error):
    """Return a server-requested retry delay, if one was supplied."""
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", {}) or {}
    value = headers.get("Retry-After") or headers.get("retry-after")
    if not value:
        return None
    try:
        return max(0.0, min(float(value), MAX_RETRY_DELAY))
    except (TypeError, ValueError):
        try:
            retry_at = parsedate_to_datetime(str(value))
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            return max(0.0, min(
                (retry_at - datetime.now(timezone.utc)).total_seconds(),
                MAX_RETRY_DELAY,
            ))
        except (TypeError, ValueError, OverflowError):
            return None


def _request_json(session, params, timeout=25, attempts=7, api_url=API_URL):
    """Call a MediaWiki API politely, respecting Retry-After and maxlag."""
    last_error = None
    for attempt in range(attempts):
        try:
            now = time.monotonic()
            previous = getattr(session, "_jarvis_last_request_at", None)
            if previous is not None:
                wait = MIN_REQUEST_INTERVAL - (now - previous)
                if wait > 0:
                    time.sleep(wait)
            setattr(session, "_jarvis_last_request_at", time.monotonic())
            response = session.get(
                api_url,
                params=params,
                headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"},
                timeout=timeout,
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise RuntimeError("MediaWiki API returned an invalid JSON object")
            if "error" in data:
                api_error = data["error"]
                code = str(api_error.get("code", "")) if isinstance(api_error, dict) else ""
                info = api_error.get("info", api_error) if isinstance(api_error, dict) else api_error
                raise RuntimeError(f"MediaWiki API error ({code}): {info}")
            return data
        except (requests.RequestException, ValueError, RuntimeError) as error:
            last_error = error
            if attempt + 1 >= attempts:
                break
            retry_after = _retry_after_seconds(error)
            response = getattr(error, "response", None)
            status = getattr(response, "status_code", None)
            if status in (429, 503):
                delay = retry_after if retry_after is not None else min(5.0 * (2 ** attempt), MAX_RETRY_DELAY)
            else:
                delay = min(1.0 * (attempt + 1), 10.0)
            time.sleep(delay)
    raise RuntimeError(
        f"MediaWiki API request failed after {attempts} attempts: {last_error}. "
        "No local database changes were made. Retry later."
    )


def discover_changed_articles(session, start_utc, end_utc):
    """Enumerate main-namespace pages created or edited in a UTC window."""
    params = {
        "action": "query",
        "list": "recentchanges",
        "rcstart": start_utc,
        "rcend": end_utc,
        "rcdir": "older",
        "rcnamespace": 0,
        "rctype": "new|edit",
        "rctoponly": 1,
        "rcshow": "!redirect",
        "rcprop": "title|ids|timestamp|flags",
        "rclimit": "max",
        "maxlag": 5,
        "format": "json",
    }
    discovered = {}
    while True:
        data = _request_json(session, params)
        items = data.get("query", {}).get("recentchanges", [])
        if not isinstance(items, list):
            raise RuntimeError("Wikipedia recent-changes response was malformed")
        for item in items:
            if not isinstance(item, dict) or item.get("ns") != 0:
                continue
            if item.get("type") not in {"new", "edit"} or "redirect" in item:
                continue
            title = str(item.get("title", "")).strip()
            if title:
                discovered.setdefault(title.casefold(), title)
        continuation = data.get("continue")
        if not isinstance(continuation, dict) or not continuation:
            break
        params.update(continuation)
    return tuple(discovered.values())


def discover_new_articles(session, start_utc, end_utc):
    """Backward-compatible name; now returns all changed main-namespace pages."""
    return discover_changed_articles(session, start_utc, end_utc)


def fetch_article_records(session, titles):
    """Fetch plain-text page extracts plus linked Wikidata item identifiers."""
    records = []
    for offset in range(0, len(titles), BATCH_SIZE):
        batch = titles[offset:offset + BATCH_SIZE]
        data = _request_json(session, {
            "action": "query",
            "prop": "extracts|pageprops",
            "ppprop": "wikibase_item",
            "titles": "|".join(batch),
            "redirects": 1,
            "explaintext": 1,
            "exsectionformat": "plain",
            "formatversion": 2,
            "maxlag": 5,
            "format": "json",
        })
        pages = data.get("query", {}).get("pages", [])
        if not isinstance(pages, list):
            raise RuntimeError("Wikipedia extracts response was malformed")
        for page in pages:
            if not isinstance(page, dict) or page.get("missing"):
                continue
            title = str(page.get("title", "")).strip()
            body = str(page.get("extract", "")).strip()
            if not title or len(body) < 40:
                continue
            if re.match(r"^\s*#redirect\b", body, re.I) or len(body) > MAX_ARTICLE_CHARS:
                continue
            pageprops = page.get("pageprops", {})
            qid = pageprops.get("wikibase_item", "") if isinstance(pageprops, dict) else ""
            if not re.fullmatch(r"Q[1-9][0-9]*", str(qid)):
                qid = ""
            records.append((title, body, str(qid)))
    return records


def fetch_article_extracts(session, titles):
    """Backward-compatible two-field view of the article record fetcher."""
    return [(title, body) for title, body, _qid in fetch_article_records(session, titles)]


def fetch_wikidata_entities(session, qids):
    """Download English labels/descriptions/aliases for a small QID batch."""
    normalized = tuple(dict.fromkeys(
        str(qid) for qid in qids if re.fullmatch(r"Q[1-9][0-9]*", str(qid))
    ))
    entities = []
    for offset in range(0, len(normalized), WIKIDATA_BATCH_SIZE):
        batch = normalized[offset:offset + WIKIDATA_BATCH_SIZE]
        data = _request_json(session, {
            "action": "wbgetentities",
            "ids": "|".join(batch),
            "props": "labels|descriptions|aliases",
            "languages": "en",
            "format": "json",
            "maxlag": 5,
        }, api_url=WIKIDATA_API_URL)
        values = data.get("entities", {})
        if not isinstance(values, dict):
            raise RuntimeError("Wikidata entity response was malformed")
        for qid, item in values.items():
            if not isinstance(item, dict) or item.get("missing"):
                continue
            labels = item.get("labels")
            descriptions = item.get("descriptions")
            aliases_by_language = item.get("aliases")
            label_record = labels.get("en") if isinstance(labels, dict) else None
            description_record = (
                descriptions.get("en") if isinstance(descriptions, dict) else None
            )
            alias_rows = (
                aliases_by_language.get("en")
                if isinstance(aliases_by_language, dict) else []
            )
            label = label_record.get("value", "") if isinstance(label_record, dict) else ""
            description = (
                description_record.get("value", "")
                if isinstance(description_record, dict) else ""
            )
            aliases = [
                str(row.get("value", "")).strip()
                for row in alias_rows if isinstance(row, dict) and row.get("value")
            ] if isinstance(alias_rows, list) else []
            label = str(label).strip()
            description = str(description).strip()
            if label and description:
                entities.append({
                    "qid": str(qid), "label": label, "description": description,
                    "aliases": " | ".join(dict.fromkeys(aliases[:20])),
                    "modified": str(item.get("modified", "")),
                    "source_url": f"https://www.wikidata.org/wiki/{qid}",
                })
    return entities


def _validate_database(connection):
    row = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='wiki'"
    ).fetchone()
    sql = row[0] if row and row[0] else ""
    if "using fts5" not in sql.casefold():
        raise RuntimeError(
            "The selected database does not contain the expected FTS5 table 'wiki'; no changes were made."
        )
    if re.search(r"\bcontent\s*=", sql, re.I):
        raise RuntimeError(
            "The 'wiki' FTS5 table uses external content. This updater will not risk modifying its source table."
        )
    columns = {
        str(row[1]).casefold()
        for row in connection.execute("PRAGMA table_info('wiki')").fetchall()
    }
    if not {"title", "body"}.issubset(columns):
        raise RuntimeError("The 'wiki' table must have title and body columns; no changes were made.")


def _initialize_database(path):
    """Create a new JARVIS-owned cache, or add only cache metadata to a valid one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    existed = path.is_file()
    with closing(sqlite3.connect(str(path), timeout=30)) as connection:
        connection.execute("PRAGMA busy_timeout = 30000")
        if not existed:
            connection.execute("CREATE VIRTUAL TABLE wiki USING fts5(title, body)")
        _validate_database(connection)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS jarvis_update_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS wikidata_entities (
                qid TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                description TEXT NOT NULL,
                aliases TEXT NOT NULL DEFAULT '',
                modified_utc TEXT NOT NULL DEFAULT '',
                fetched_utc TEXT NOT NULL,
                source_url TEXT NOT NULL,
                license TEXT NOT NULL DEFAULT 'CC0 1.0'
            )
        """)
        connection.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS wikidata_search USING fts5(
                qid UNINDEXED, label, description, aliases,
                tokenize='unicode61 remove_diacritics 2'
            )
        """)
        ensure_crossref_schema(connection)
        connection.commit()


def _make_backup(connection, db_path, now):
    stamp = now.astimezone(timezone.utc).strftime("%Y%m%d_%H%M%S_%f_utc")
    backup = db_path.with_name(db_path.name + f".before_update_{stamp}.bak")
    target = sqlite3.connect(str(backup), timeout=30)
    try:
        connection.backup(target)
        target.commit()
    finally:
        target.close()
    return backup


def _state_value(connection, key):
    row = connection.execute(
        "SELECT value FROM jarvis_update_state WHERE key = ?", (key,)
    ).fetchone()
    return row[0] if row else ""


def _stale_wikidata_ids(connection, cutoff_utc):
    return tuple(row[0] for row in connection.execute(
        "SELECT qid FROM wikidata_entities WHERE fetched_utc < ? "
        "ORDER BY fetched_utc ASC LIMIT ?",
        (cutoff_utc, WIKIDATA_REFRESH_LIMIT),
    ).fetchall())


def _store_wikidata_entity(connection, entity, fetched_utc):
    old = connection.execute(
        "SELECT 1 FROM wikidata_entities WHERE qid = ?", (entity["qid"],)
    ).fetchone()
    connection.execute("""
        INSERT INTO wikidata_entities(
            qid, label, description, aliases, modified_utc,
            fetched_utc, source_url, license
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'CC0 1.0')
        ON CONFLICT(qid) DO UPDATE SET
            label=excluded.label,
            description=excluded.description,
            aliases=excluded.aliases,
            modified_utc=excluded.modified_utc,
            fetched_utc=excluded.fetched_utc,
            source_url=excluded.source_url,
            license='CC0 1.0'
    """, (
        entity["qid"], entity["label"], entity["description"],
        entity["aliases"], entity["modified"], fetched_utc,
        entity["source_url"],
    ))
    connection.execute("DELETE FROM wikidata_search WHERE qid = ?", (entity["qid"],))
    connection.execute("""
        INSERT INTO wikidata_search(qid, label, description, aliases)
        VALUES (?, ?, ?, ?)
    """, (
        entity["qid"], entity["label"], entity["description"], entity["aliases"],
    ))
    return not old


def _stale_crossref_dois(connection, cutoff_utc):
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='crossref_records'"
    ).fetchone()
    if not exists:
        return ()
    return tuple(row[0] for row in connection.execute(
        "SELECT doi FROM crossref_records WHERE fetched_utc < ? "
        "ORDER BY fetched_utc ASC LIMIT ?",
        (cutoff_utc, CROSSREF_REFRESH_LIMIT),
    ).fetchall())


def fetch_crossref_updates(session, dois):
    """Refresh a small batch of cached Crossref records without fetching abstracts."""
    normalized = tuple(dict.fromkeys(str(doi).strip().lower() for doi in dois if doi))
    if not normalized:
        return []
    params = {
        "filter": ",".join(f"doi:{doi}" for doi in normalized),
        "rows": len(normalized),
        "select": "DOI,title,author,published,published-online,published-print,created,container-title,publisher,type,URL,indexed",
    }
    response = session.get(
        CROSSREF_API_URL, params=params,
        headers={"User-Agent": "JARVIS/0.1 personal knowledge-cache updater"},
        timeout=25,
    )
    response.raise_for_status()
    data = response.json()
    items = data.get("message", {}).get("items", []) if isinstance(data, dict) else []
    if not isinstance(items, list):
        raise RuntimeError("Crossref returned a malformed refresh response")
    return [item for item in items if normalize_crossref_item(item)]


def update_database(db_path=DEFAULT_DB, days=20, session=None, now=None, dry_run=False):
    if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 29:
        raise ValueError("days must be an integer between 1 and 29")
    path = Path(db_path).expanduser().resolve()
    if not dry_run and path == LEGACY_DB.expanduser().resolve():
        raise ValueError(
            "Refusing to modify the legacy ~/SEIA Wikipedia database. "
            "Use JARVIS's separate knowledge-cache path instead."
        )
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)

    if not dry_run:
        _initialize_database(path)
    client = session or requests.Session()
    last_success = ""
    stale_qids = ()
    stale_crossref_dois = ()
    if path.is_file():
        with closing(sqlite3.connect(str(path), timeout=30)) as connection:
            connection.execute("PRAGMA busy_timeout = 30000")
            _validate_database(connection)
            state_exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='jarvis_update_state'"
            ).fetchone()
            if state_exists:
                last_success = _state_value(connection, "last_success_utc")
            wikidata_exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='wikidata_entities'"
            ).fetchone()
            cutoff_utc = _utc_timestamp(current - timedelta(days=5))
            if wikidata_exists:
                stale_qids = _stale_wikidata_ids(connection, cutoff_utc)
            stale_crossref_dois = _stale_crossref_dois(connection, cutoff_utc)

    # A persisted cursor prevents gaps when Android delays a scheduled job. The
    # MediaWiki RecentChanges API has a bounded history window; fail safely if
    # the device has been offline for longer than that supported window.
    if last_success:
        end_time = _parse_timestamp(last_success)
        gap_days = (current - end_time).total_seconds() / 86400
        if gap_days > 29:
            raise RuntimeError(
                "The last successful update is more than 29 days old. "
                "The RecentChanges API window may no longer cover the gap; "
                "no data was changed. Run a full database refresh or restore a recent backup."
            )
    else:
        end_time = current - timedelta(days=days)
    start_utc = _utc_timestamp(current)
    end_utc = _utc_timestamp(end_time)
    window_days = max(1, int((current - end_time).total_seconds() // 86400) or 1)

    titles = discover_changed_articles(client, start_utc, end_utc)
    records = fetch_article_records(client, titles) if titles else []
    skipped = max(0, len(titles) - len(records))
    new_qids = [record[2] for record in records if record[2]]
    qids_to_refresh = tuple(dict.fromkeys(new_qids + list(stale_qids)))
    entities = fetch_wikidata_entities(client, qids_to_refresh) if qids_to_refresh else []
    crossref_records = []
    crossref_error = ""
    if stale_crossref_dois:
        try:
            crossref_records = fetch_crossref_updates(client, stale_crossref_dois)
        except (requests.RequestException, ValueError, RuntimeError) as error:
            # A temporary Crossref failure must not block the independent
            # Wikipedia/Wikidata refresh. Old records remain marked stale and
            # will be retried on the next scheduled run.
            crossref_error = str(error)

    if dry_run:
        return UpdateReport(
            window_days, start_utc, end_utc, len(titles), len(records),
            skipped=skipped, database_path=str(path),
            crossref_error=crossref_error,
        )

    # A normal update always creates its new database before the write phase.
    if not path.is_file():
        _initialize_database(path)
    with closing(sqlite3.connect(str(path), timeout=30)) as connection:
        connection.execute("PRAGMA busy_timeout = 30000")
        _validate_database(connection)
        backup_path = ""
        if records or entities or crossref_records:
            backup_path = str(_make_backup(connection, path, current))
        added = updated = already_present = 0
        wikidata_added = wikidata_updated = 0
        crossref_updated = 0
        fetched_utc = _utc_timestamp(current)
        try:
            connection.execute("BEGIN IMMEDIATE")
            for title, body, _qid in records:
                existing = connection.execute(
                    "SELECT rowid FROM wiki WHERE title = ? COLLATE NOCASE LIMIT 1",
                    (title,),
                ).fetchone()
                if existing:
                    connection.execute(
                        "UPDATE wiki SET title = ?, body = ? WHERE rowid = ?",
                        (title, body, existing[0]),
                    )
                    already_present += 1
                    updated += 1
                else:
                    connection.execute(
                        "INSERT INTO wiki(title, body) VALUES (?, ?)",
                        (title, body),
                    )
                    added += 1
            for entity in entities:
                if _store_wikidata_entity(connection, entity, fetched_utc):
                    wikidata_added += 1
                else:
                    wikidata_updated += 1
            if crossref_records:
                crossref_updated = upsert_crossref_records(
                    connection, crossref_records, fetched_utc
                )
            connection.execute("""
                INSERT INTO jarvis_update_state(key, value)
                VALUES('last_attempt_utc', ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """, (fetched_utc,))
            # Every API page was fetched successfully before this transaction.
            # Missing/deleted/too-short pages are counted as skipped, but do
            # not block the cursor forever; transport/API failures raise before
            # reaching this write phase and therefore cannot advance it.
            connection.execute("""
                INSERT INTO jarvis_update_state(key, value)
                VALUES('last_success_utc', ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """, (fetched_utc,))
            connection.commit()
        except Exception:
            connection.rollback()
            raise

    return UpdateReport(
        window_days, start_utc, end_utc, len(titles), len(records),
        added, already_present, skipped, backup_path,
        updated, wikidata_added, wikidata_updated, str(path),
        crossref_updated, crossref_error,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Refresh JARVIS's private Wikipedia, Wikidata and Crossref knowledge cache."
    )
    parser.add_argument("--db", default=str(DEFAULT_DB), help="JARVIS knowledge-cache database path")
    parser.add_argument("--days", type=int, default=20, help="Initial catch-up window in days (default: 20; maximum: 29); later runs use the saved update cursor")
    parser.add_argument("--dry-run", action="store_true", help="Inspect remote changes without writing")
    parser.add_argument("--scheduled", action="store_true", help="Print only the scheduler success/failure status")
    args = parser.parse_args(argv)

    try:
        report = update_database(args.db, args.days, dry_run=args.dry_run)
    except (OSError, sqlite3.Error, requests.RequestException, RuntimeError, ValueError) as error:
        print("DB update failed." if args.scheduled else f"Update aborted safely: {error}")
        if args.scheduled:
            print(str(error))
        return 2

    if args.scheduled:
        if report.crossref_error:
            print(f"Crossref refresh deferred: {report.crossref_error}")
        if args.dry_run:
            print("Dry run complete; database was not changed.")
        else:
            print("DB updated")
        return 0
    print(f"Knowledge update window: {report.end_utc} to {report.start_utc}")
    print(f"Wikipedia changed pages found: {report.discovered}")
    print(f"Wikipedia pages downloaded: {report.downloaded}")
    if args.dry_run:
        print("Dry run only; local database was not changed.")
        return 0
    print(f"Wikipedia articles added: {report.added}")
    print(f"Wikipedia articles refreshed: {report.updated}")
    print(f"Wikidata entities added: {report.wikidata_added}")
    print(f"Wikidata entities refreshed: {report.wikidata_updated}")
    print(f"Crossref records refreshed: {report.crossref_updated}")
    if report.crossref_error:
        print(f"Crossref refresh deferred: {report.crossref_error}")
    print(f"Skipped/unavailable pages: {report.skipped}")
    if report.backup_path:
        print(f"Backup created: {report.backup_path}")
    print(f"Database: {report.database_path}")
    print("DB updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
