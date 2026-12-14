import hashlib
import json
import sqlite3
from contextlib import nullcontext
from pathlib import Path

from config.settings import SEARCH_INDEX_DB_PATH
from database.manager import DatabaseManager
from memory.text import tokenize


class DocumentStore:
    """Persistent document storage with an isolated FTS5/BM25 search index.

    Web documents and their chunks remain in the configured application DB.
    The derived full-text index lives in a separate SQLite file so enabling or
    rebuilding it never changes Stack Memory tables or user-taught facts.
    """

    INDEX_VERSION = "1"

    def __init__(self, db_path=None, index_db_path=None):
        self.database = (
            DatabaseManager(db_path)
            if db_path is not None
            else DatabaseManager()
        )
        if index_db_path is not None:
            resolved_index_path = Path(index_db_path)
        elif db_path is None:
            resolved_index_path = SEARCH_INDEX_DB_PATH
        else:
            primary_path = Path(db_path)
            resolved_index_path = Path(str(primary_path) + ".search_index.db")
        self.index_database = DatabaseManager(resolved_index_path)
        self._fts5_available = False
        self._index_dirty = True
        self.initialize()

    def connect(self):
        return self.database.connect()

    def initialize(self):
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    canonical_url TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    description TEXT NOT NULL DEFAULT '',
                    author TEXT NOT NULL DEFAULT '',
                    published_at TEXT NOT NULL DEFAULT '',
                    modified_at TEXT NOT NULL DEFAULT '',
                    language TEXT NOT NULL DEFAULT '',
                    fetched_at TEXT NOT NULL DEFAULT '',
                    etag TEXT NOT NULL DEFAULT '',
                    http_last_modified TEXT NOT NULL DEFAULT '',
                    content_hash TEXT NOT NULL DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS document_chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    section_index INTEGER NOT NULL,
                    section_title TEXT NOT NULL,
                    heading_path TEXT NOT NULL,
                    text TEXT NOT NULL,
                    block_indices TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    canonical_url TEXT NOT NULL,
                    FOREIGN KEY(document_id) REFERENCES documents(id)
                    ON DELETE CASCADE,
                    UNIQUE(document_id, chunk_index)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_document_chunks_document
                ON document_chunks(document_id)
            """)
            document_columns = {
                row[1] for row in db.execute("PRAGMA table_info(documents)").fetchall()
            }
            for column in (
                "author", "published_at", "modified_at", "language",
                "fetched_at", "etag", "http_last_modified", "content_hash",
            ):
                if column not in document_columns:
                    db.execute(
                        f"ALTER TABLE documents ADD COLUMN {column} TEXT NOT NULL DEFAULT ''"
                    )
            db.execute("CREATE INDEX IF NOT EXISTS idx_documents_published ON documents(published_at)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_documents_fetched ON documents(fetched_at)")

        self._initialize_search_index()
        if self._fts5_available:
            self._rebuild_search_index_if_needed()

    def _initialize_search_index(self):
        try:
            with self.index_database.connect() as db:
                db.execute("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS chunk_search USING fts5(
                        chunk_id UNINDEXED,
                        document_id UNINDEXED,
                        title,
                        section_title,
                        heading_path,
                        text,
                        source_url UNINDEXED,
                        canonical_url UNINDEXED,
                        tokenize='unicode61 remove_diacritics 2'
                    )
                """)
                db.execute("""
                    CREATE TABLE IF NOT EXISTS search_index_meta (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    )
                """)
            self._fts5_available = True
        except sqlite3.OperationalError as error:
            # Some Android/system SQLite builds omit FTS5. Keep JARVIS usable
            # with the bounded lexical fallback instead of failing startup.
            if "fts5" in str(error).casefold() or "no such module" in str(error).casefold():
                self._fts5_available = False
                return
            raise

    def _read_source_rows_and_signature(self):
        """Read canonical chunks and fingerprint their indexed content."""
        with self.connect() as db:
            rows = db.execute("""
                SELECT c.id, c.document_id, d.title, c.section_title,
                       c.heading_path, c.text, c.source_url, c.canonical_url
                FROM document_chunks c
                JOIN documents d ON d.id = c.document_id
                ORDER BY c.id
            """).fetchall()

        digest = hashlib.sha256()
        for row in rows:
            payload = json.dumps(
                tuple(row), ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            digest.update(len(payload).to_bytes(8, "big"))
            digest.update(payload)
        return rows, digest.hexdigest()

    def _set_search_index_meta(self, db, key, value):
        db.execute("""
            INSERT INTO search_index_meta(key, value) VALUES(?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """, (key, value))

    def _rebuild_search_index_if_needed(self):
        if not self._fts5_available:
            return

        rows, source_signature = self._read_source_rows_and_signature()
        with self.index_database.connect() as index_db:
            indexed_count = index_db.execute(
                "SELECT COUNT(*) FROM chunk_search"
            ).fetchone()[0]
            metadata = dict(index_db.execute(
                "SELECT key, value FROM search_index_meta"
            ).fetchall())
            if (
                indexed_count == len(rows)
                and metadata.get("version") == self.INDEX_VERSION
                and metadata.get("source_signature") == source_signature
            ):
                self._index_dirty = False
                return

            index_db.execute("DELETE FROM chunk_search")
            if rows:
                index_db.executemany("""
                    INSERT INTO chunk_search(
                        chunk_id, document_id, title, section_title, heading_path,
                        text, source_url, canonical_url
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                """, rows)
            self._set_search_index_meta(index_db, "version", self.INDEX_VERSION)
            self._set_search_index_meta(
                index_db, "source_signature", source_signature
            )
        self._index_dirty = False

    def _sync_search_index_document(self, document_id):
        """Synchronize one committed document without touching Stack Memory schema."""
        if not self._fts5_available:
            return
        with self.connect() as db:
            rows = db.execute("""
                SELECT c.id, c.document_id, d.title, c.section_title,
                       c.heading_path, c.text, c.source_url, c.canonical_url
                FROM document_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE c.document_id = ?
                ORDER BY c.chunk_index
            """, (document_id,)).fetchall()
        _all_rows, source_signature = self._read_source_rows_and_signature()
        with self.index_database.connect() as index_db:
            index_db.execute(
                "DELETE FROM chunk_search WHERE document_id = ?",
                (document_id,),
            )
            if rows:
                index_db.executemany("""
                    INSERT INTO chunk_search(
                        chunk_id, document_id, title, section_title, heading_path,
                        text, source_url, canonical_url
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                """, rows)
            self._set_search_index_meta(
                index_db, "version", self.INDEX_VERSION
            )
            self._set_search_index_meta(
                index_db, "source_signature", source_signature
            )
        self._index_dirty = False

    def save(self, result, connection=None):
        if not hasattr(result, "document") or not hasattr(result, "chunks"):
            raise TypeError("Expected a document processing result")

        document = result.document

        required = (
            "title", "source_url", "canonical_url", "description"
        )
        if any(not hasattr(document, name) for name in required):
            raise TypeError("Invalid structured document")

        for name in required:
            if not isinstance(getattr(document, name), str):
                raise TypeError(f"Document {name} must be a string")

        if not document.title.strip():
            raise ValueError("Document title is required")
        if not document.source_url.strip():
            raise ValueError("Document source URL is required")
        if not document.canonical_url.strip():
            raise ValueError("Document canonical URL is required")

        try:
            chunks = tuple(result.chunks)
        except TypeError as exc:
            raise TypeError("Document chunks must be iterable") from exc

        prepared = []
        for chunk in chunks:
            fields = (
                "index", "section_index", "section_title",
                "heading_path", "text", "block_indices",
                "source_url", "canonical_url"
            )
            if any(not hasattr(chunk, name) for name in fields):
                raise TypeError("Invalid document chunk")

            if (
                not isinstance(chunk.index, int)
                or isinstance(chunk.index, bool)
                or chunk.index < 0
                or not isinstance(chunk.section_index, int)
                or isinstance(chunk.section_index, bool)
                or chunk.section_index < 0
            ):
                raise ValueError("Invalid chunk indices")

            if (
                not isinstance(chunk.section_title, str)
                or not isinstance(chunk.text, str)
                or not chunk.text.strip()
                or not isinstance(chunk.source_url, str)
                or not isinstance(chunk.canonical_url, str)
            ):
                raise ValueError("Invalid chunk content or source")

            try:
                heading_path = tuple(chunk.heading_path)
                block_indices = tuple(chunk.block_indices)
            except TypeError as exc:
                raise TypeError("Chunk metadata must be iterable") from exc

            if not all(isinstance(item, str) for item in heading_path):
                raise TypeError("Heading path must contain strings")

            if any(
                not isinstance(item, int)
                or isinstance(item, bool)
                or item < 0
                for item in block_indices
            ):
                raise ValueError("Block indices must be non-negative integers")

            prepared.append((
                chunk.index,
                chunk.section_index,
                chunk.section_title,
                json.dumps(heading_path),
                chunk.text,
                json.dumps(block_indices),
                chunk.source_url,
                chunk.canonical_url,
            ))

        if len({item[0] for item in prepared}) != len(prepared):
            raise ValueError("Chunk indices must be unique")

        transaction = (
            self.connect() if connection is None
            else nullcontext(connection)
        )
        with transaction as db:
            # Preserve both content and metadata when an existing document is
            # re-submitted without any usable chunks.
            if not prepared:
                existing = db.execute(
                    "SELECT id FROM documents WHERE canonical_url = ?",
                    (document.canonical_url,),
                ).fetchone()
                if existing:
                    existing_chunks = db.execute(
                        "SELECT 1 FROM document_chunks WHERE document_id = ? LIMIT 1",
                        (existing[0],),
                    ).fetchone()
                    if existing_chunks:
                        return existing[0]

            content_hash = hashlib.sha256(
                (document.description + "\n" + "\n".join(
                    chunk[4] for chunk in prepared
                )).encode("utf-8", errors="replace")
            ).hexdigest()
            metadata = tuple(
                str(getattr(document, name, "") or "")
                for name in (
                    "author", "published_at", "modified_at", "language",
                    "fetched_at", "etag", "http_last_modified",
                )
            )
            db.execute("""
                INSERT INTO documents(
                    title, source_url, canonical_url, description,
                    author, published_at, modified_at, language, fetched_at,
                    etag, http_last_modified, content_hash
                )
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(canonical_url) DO UPDATE SET
                    title = excluded.title,
                    source_url = excluded.source_url,
                    description = excluded.description,
                    author = excluded.author,
                    published_at = excluded.published_at,
                    modified_at = excluded.modified_at,
                    language = excluded.language,
                    fetched_at = excluded.fetched_at,
                    etag = excluded.etag,
                    http_last_modified = excluded.http_last_modified,
                    content_hash = excluded.content_hash,
                    updated_at = CURRENT_TIMESTAMP
            """, (
                document.title.strip(), document.source_url,
                document.canonical_url, document.description, *metadata,
                content_hash,
            ))

            row = db.execute(
                "SELECT id FROM documents WHERE canonical_url = ?",
                (document.canonical_url,)
            ).fetchone()

            document_id = row[0]

            db.execute(
                "DELETE FROM document_chunks WHERE document_id = ?",
                (document_id,)
            )

            db.executemany("""
                INSERT INTO document_chunks(
                    document_id, chunk_index, section_index,
                    section_title, heading_path, text, block_indices,
                    source_url, canonical_url
                )
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, [
                (document_id, *chunk)
                for chunk in prepared
            ])

        # Index only after an internally-owned transaction has committed.
        # When an ingestion pipeline supplies its own connection, defer the
        # rebuild until the next retrieval, after that outer transaction ends.
        if self._fts5_available:
            self._index_dirty = True
            if connection is None:
                try:
                    self._sync_search_index_document(document_id)
                except sqlite3.Error:
                    self._fts5_available = False
        return document_id

    def find_chunks(self, query, limit=5):
        if not isinstance(query, str):
            raise TypeError("Query must be a string")
        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or limit < 1
        ):
            raise ValueError("Limit must be a positive integer")

        query_words = tokenize(query)
        if not query_words:
            return []

        if self._fts5_available:
            try:
                if self._index_dirty:
                    self._rebuild_search_index_if_needed()
                results = self._find_chunks_fts(query_words, limit)
                if results is not None:
                    return results
            except sqlite3.Error:
                # A corrupted/unavailable derived index must not prevent
                # retrieval from the canonical document tables.
                self._fts5_available = False

        return self._find_chunks_like(query, limit)

    def _find_chunks_fts(self, query_words, limit):
        terms = sorted(
            term for term in query_words
            if term and all(char.isalnum() or char in "+#." for char in term)
        )
        if not terms:
            return None

        # First require every query term; if that produces too few candidates,
        # use OR retrieval to preserve recall. BM25 weights favor title and
        # heading matches while still ranking body text.
        expressions = [
            " AND ".join(f'"{term.replace(chr(34), chr(34) * 2)}"' for term in terms),
            " OR ".join(f'"{term.replace(chr(34), chr(34) * 2)}"' for term in terms),
        ]
        candidate_limit = min(max(limit * 20, 100), 1000)
        rows_by_id = {}
        with self.index_database.connect() as db:
            for expression in expressions:
                rows = db.execute("""
                    SELECT
                        chunk_id, document_id, title, section_title,
                        heading_path, text, source_url, canonical_url,
                        bm25(chunk_search, 0.0, 0.0, 8.0, 5.0, 4.0, 1.0, 0.0, 0.0)
                    FROM chunk_search
                    WHERE chunk_search MATCH ?
                    ORDER BY 9 ASC
                    LIMIT ?
                """, (expression, candidate_limit)).fetchall()
                for row in rows:
                    key = int(row[0])
                    rank = float(row[8])
                    previous = rows_by_id.get(key)
                    # AND-query results rank before OR-only matches. Within
                    # each group, FTS5's lower BM25 value is more relevant.
                    group = 0 if " AND " in expression else 1
                    candidate = (group, rank, row)
                    if previous is None or candidate[:2] < previous[:2]:
                        rows_by_id[key] = candidate
                if len(rows_by_id) >= limit:
                    break

        ranked = sorted(rows_by_id.values(), key=lambda item: (item[0], item[1]))
        results = []
        for _group, rank, row in ranked:
            text_words = tokenize(row[5])
            metadata_words = tokenize(
                row[2] + " " + row[3] + " " + row[4]
            )
            text_matches = query_words & text_words
            metadata_matches = query_words & metadata_words
            lexical_score = (
                len(text_matches) + 0.5 * len(metadata_matches)
            ) / len(query_words)
            results.append({
                "id": int(row[0]),
                "document_id": int(row[1]),
                "title": row[2],
                "chunk_index": None,
                "section_index": None,
                "section_title": row[3],
                "heading_path": tuple(
                    json.loads(row[4]) if row[4].startswith("[") else ()
                ),
                "text": row[5],
                "block_indices": (),
                "source_url": row[6],
                "canonical_url": row[7],
                "score": lexical_score,
                "bm25_score": -rank,
            })

        # FTS index metadata stores chunk/document IDs and source text. Fetch
        # canonical structural metadata for these candidate IDs in one query.
        if results:
            ids = [item["id"] for item in results]
            placeholders = ",".join("?" for _ in ids)
            with self.connect() as db:
                structural = db.execute(f"""
                    SELECT id, chunk_index, section_index, block_indices, heading_path
                    FROM document_chunks WHERE id IN ({placeholders})
                """, ids).fetchall()
            by_id = {row[0]: row for row in structural}
            for item in results:
                row = by_id.get(item["id"])
                if row:
                    item["chunk_index"] = row[1]
                    item["section_index"] = row[2]
                    item["block_indices"] = tuple(json.loads(row[3]))
                    item["heading_path"] = tuple(json.loads(row[4]))
        return results[:limit]

    def _find_chunks_like(self, query, limit=5):
        if not isinstance(query, str):
            raise TypeError("Query must be a string")
        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or limit < 1
        ):
            raise ValueError("Limit must be a positive integer")

        query_words = tokenize(query)
        if not query_words:
            return []

        # SQL narrows the candidate set before Python scoring. This avoids
        # materializing the entire document corpus for every RAG query.
        terms = sorted(query_words)
        clauses = []
        parameters = []
        for term in terms:
            pattern = f"%{term}%"
            clauses.append(
                "(lower(c.text) LIKE ? OR lower(d.title) LIKE ? "
                "OR lower(c.section_title) LIKE ? OR lower(c.heading_path) LIKE ?)"
            )
            parameters.extend((pattern, pattern, pattern, pattern))
        where = " OR ".join(clauses)
        rank_expression = " + ".join(
            "(CASE WHEN lower(c.text) LIKE ? THEN 1 ELSE 0 END)"
            for _term in terms
        )
        rank_parameters = [f"%{term}%" for term in terms]
        candidate_limit = min(max(limit * 40, 100), 1000)
        with self.connect() as db:
            rows = db.execute(f"""
                SELECT
                    c.id, c.document_id, d.title,
                    c.chunk_index, c.section_index,
                    c.section_title, c.heading_path,
                    c.text, c.block_indices,
                    c.source_url, c.canonical_url
                FROM document_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE {where}
                ORDER BY ({rank_expression}) DESC, c.id DESC
                LIMIT ?
            """, (*parameters, *rank_parameters, candidate_limit)).fetchall()

        results = []

        for row in rows:
            text_words = tokenize(row[7])
            metadata_words = tokenize(
                row[2] + " " + row[5] + " " + " ".join(
                    json.loads(row[6])
                )
            )

            text_matches = query_words & text_words
            metadata_matches = query_words & metadata_words
            score = (
                len(text_matches) + 0.5 * len(metadata_matches)
            ) / len(query_words)

            if score <= 0:
                continue

            results.append({
                "id": row[0],
                "document_id": row[1],
                "title": row[2],
                "chunk_index": row[3],
                "section_index": row[4],
                "section_title": row[5],
                "heading_path": tuple(json.loads(row[6])),
                "text": row[7],
                "block_indices": tuple(json.loads(row[8])),
                "source_url": row[9],
                "canonical_url": row[10],
                "score": score,
            })

        results.sort(
            key=lambda item: (-item["score"], item["id"])
        )
        return results[:limit]

    def get_document(self, document_id):
        with self.connect() as db:
            row = db.execute("""
                SELECT id, title, source_url, canonical_url, description,
                       author, published_at, modified_at, language, fetched_at,
                       etag, http_last_modified, content_hash, created_at, updated_at
                FROM documents WHERE id = ?
            """, (document_id,)).fetchone()

        if row is None:
            return None

        return {
            "id": row[0],
            "title": row[1],
            "source_url": row[2],
            "canonical_url": row[3],
            "description": row[4],
            "author": row[5],
            "published_at": row[6],
            "modified_at": row[7],
            "language": row[8],
            "fetched_at": row[9],
            "etag": row[10],
            "http_last_modified": row[11],
            "content_hash": row[12],
            "created_at": row[13],
            "updated_at": row[14],
        }

    def mark_document_checked(self, document_id, fetched_at, etag="", http_last_modified=""):
        """Record a successful conditional check without rewriting document content."""
        if not isinstance(document_id, int) or isinstance(document_id, bool) or document_id < 1:
            raise ValueError("document_id must be a positive integer")
        if not isinstance(fetched_at, str) or not fetched_at.strip():
            raise ValueError("fetched_at must be a non-empty string")
        with self.connect() as db:
            cursor = db.execute("""
                UPDATE documents
                SET fetched_at = ?,
                    etag = CASE WHEN ? = '' THEN etag ELSE ? END,
                    http_last_modified = CASE WHEN ? = '' THEN http_last_modified ELSE ? END,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (
                fetched_at, etag, etag, http_last_modified,
                http_last_modified, document_id,
            ))
            if cursor.rowcount != 1:
                raise ValueError("Document to mark as checked does not exist")
        return True

    def find_stale_documents(self, max_age_days=30, limit=100):
        """Return indexed documents whose fetch metadata is older than a TTL."""
        if not isinstance(max_age_days, int) or isinstance(max_age_days, bool) or max_age_days < 0:
            raise ValueError("max_age_days must be a non-negative integer")
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit must be a positive integer")
        with self.connect() as db:
            rows = db.execute("""
                SELECT id, title, source_url, canonical_url, fetched_at,
                       etag, http_last_modified
                FROM documents
                WHERE fetched_at = ''
                   OR datetime(fetched_at) IS NULL
                   OR datetime(fetched_at) < datetime('now', ?)
                ORDER BY CASE WHEN fetched_at = '' THEN 0 ELSE 1 END,
                         fetched_at ASC
                LIMIT ?
            """, (f"-{max_age_days} days", limit)).fetchall()
        keys = (
            "id", "title", "source_url", "canonical_url", "fetched_at",
            "etag", "http_last_modified",
        )
        return [dict(zip(keys, row)) for row in rows]

    def get_document_by_url(self, canonical_url):
        if not isinstance(canonical_url, str) or not canonical_url.strip():
            raise ValueError("Canonical URL is required")
        with self.connect() as db:
            row = db.execute(
                "SELECT id FROM documents WHERE canonical_url = ?",
                (canonical_url.strip(),),
            ).fetchone()
        return self.get_document(row[0]) if row else None

    def count_documents(self):
        with self.connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM documents"
            ).fetchone()[0]

    def count_chunks(self):
        with self.connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM document_chunks"
            ).fetchone()[0]
