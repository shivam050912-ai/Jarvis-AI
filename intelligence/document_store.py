import json
from contextlib import nullcontext

from database.manager import DatabaseManager
from memory.text import tokenize


class DocumentStore:
    def __init__(self, db_path=None):
        self.database = (
            DatabaseManager(db_path)
            if db_path is not None
            else DatabaseManager()
        )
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
            db.execute("""
                INSERT INTO documents(
                    title, source_url, canonical_url, description
                )
                VALUES(?, ?, ?, ?)
                ON CONFLICT(canonical_url) DO UPDATE SET
                    title = excluded.title,
                    source_url = excluded.source_url,
                    description = excluded.description,
                    updated_at = CURRENT_TIMESTAMP
            """, (
                document.title.strip(),
                document.source_url,
                document.canonical_url,
                document.description,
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

        with self.connect() as db:
            rows = db.execute("""
                SELECT
                    c.id, c.document_id, d.title,
                    c.chunk_index, c.section_index,
                    c.section_title, c.heading_path,
                    c.text, c.block_indices,
                    c.source_url, c.canonical_url
                FROM document_chunks c
                JOIN documents d ON d.id = c.document_id
            """).fetchall()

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
                SELECT id, title, source_url, canonical_url,
                       description, created_at, updated_at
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
            "created_at": row[5],
            "updated_at": row[6],
        }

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
