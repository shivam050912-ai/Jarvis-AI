"""Local cache for reusable Crossref bibliographic metadata (never abstracts)."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from config.settings import DEFAULT_KNOWLEDGE_DB_PATH


def ensure_crossref_schema(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS crossref_records (
            doi TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            authors TEXT NOT NULL DEFAULT '',
            container_title TEXT NOT NULL DEFAULT '',
            publisher TEXT NOT NULL DEFAULT '',
            work_type TEXT NOT NULL DEFAULT '',
            publication_year TEXT NOT NULL DEFAULT '',
            source_url TEXT NOT NULL,
            fetched_utc TEXT NOT NULL,
            license TEXT NOT NULL DEFAULT 'Crossref bibliographic metadata'
        )
    """)
    connection.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS crossref_search USING fts5(
            doi UNINDEXED, title, authors, container_title, publisher,
            work_type, publication_year,
            tokenize='unicode61 remove_diacritics 2'
        )
    """)


def normalize_crossref_item(item):
    if not isinstance(item, dict):
        return None
    doi = str(item.get("DOI", "")).strip().lower()
    title_values = item.get("title") or []
    title = str(title_values[0]).strip() if title_values else ""
    if not doi or not title:
        return None

    authors = []
    for author in item.get("author") or []:
        if not isinstance(author, dict):
            continue
        name = " ".join(str(author.get(key, "")).strip() for key in ("given", "family")).strip()
        if name:
            authors.append(name)
    containers = item.get("container-title") or []
    container = str(containers[0]).strip() if containers else ""
    publisher = str(item.get("publisher", "")).strip()
    work_type = str(item.get("type", "")).strip()

    date_parts = None
    for key in ("published", "published-online", "published-print", "created"):
        value = item.get(key)
        if isinstance(value, dict):
            date_parts = value.get("date-parts")
            if date_parts:
                break
    year = ""
    if isinstance(date_parts, list) and date_parts and isinstance(date_parts[0], list) and date_parts[0]:
        year = str(date_parts[0][0])

    return {
        "doi": doi,
        "title": title,
        "authors": "; ".join(dict.fromkeys(authors)),
        "container_title": container,
        "publisher": publisher,
        "work_type": work_type,
        "publication_year": year,
        "source_url": f"https://doi.org/{doi}",
    }


def upsert_crossref_records(connection, records, fetched_utc=None):
    normalized = [record for record in (normalize_crossref_item(x) for x in records) if record]
    if not normalized:
        return 0
    timestamp = fetched_utc or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ensure_crossref_schema(connection)
    for record in normalized:
        connection.execute("""
            INSERT INTO crossref_records(
                doi, title, authors, container_title, publisher, work_type,
                publication_year, source_url, fetched_utc, license
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Crossref bibliographic metadata')
            ON CONFLICT(doi) DO UPDATE SET
                title=excluded.title, authors=excluded.authors,
                container_title=excluded.container_title,
                publisher=excluded.publisher, work_type=excluded.work_type,
                publication_year=excluded.publication_year,
                source_url=excluded.source_url, fetched_utc=excluded.fetched_utc
        """, (
            record["doi"], record["title"], record["authors"],
            record["container_title"], record["publisher"],
            record["work_type"], record["publication_year"],
            record["source_url"], timestamp,
        ))
        connection.execute("DELETE FROM crossref_search WHERE doi = ?", (record["doi"],))
        connection.execute("""
            INSERT INTO crossref_search(
                doi, title, authors, container_title, publisher,
                work_type, publication_year
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            record["doi"], record["title"], record["authors"],
            record["container_title"], record["publisher"],
            record["work_type"], record["publication_year"],
        ))
    return len(normalized)


def store_crossref_records(records, db_path=None, fetched_utc=None):
    raw_records = list(records)
    if not any(normalize_crossref_item(item) for item in raw_records):
        return 0
    path = Path(db_path or DEFAULT_KNOWLEDGE_DB_PATH).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(path), timeout=30)) as connection:
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("BEGIN IMMEDIATE")
        count = upsert_crossref_records(connection, raw_records, fetched_utc)
        connection.commit()
    return count
