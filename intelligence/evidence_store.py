import json
import math
from contextlib import nullcontext

from database.manager import DatabaseManager
from memory.text import tokenize


class EvidenceStore:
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
                CREATE TABLE IF NOT EXISTS evidence_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL,
                    document_title TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    text TEXT NOT NULL,
                    term TEXT NOT NULL DEFAULT '',
                    definition TEXT NOT NULL DEFAULT '',
                    section_title TEXT NOT NULL DEFAULT '',
                    heading_path TEXT NOT NULL,
                    block_indices TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    canonical_url TEXT NOT NULL,
                    extraction_score REAL NOT NULL,
                    score_type TEXT NOT NULL DEFAULT 'heuristic',
                    verification_status TEXT NOT NULL DEFAULT 'unverified',
                    captured_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(
                        document_id, source_url, kind,
                        text, block_indices
                    )
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_evidence_document
                ON evidence_records(document_id)
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_evidence_canonical
                ON evidence_records(canonical_url)
            """)

    def save_candidates(self, document_id, candidates, document_title="", connection=None):
        if (
            not isinstance(document_id, int)
            or isinstance(document_id, bool)
            or document_id <= 0
        ):
            raise ValueError("Document ID must be a positive integer")

        if not isinstance(document_title, str):
            raise TypeError("Document title must be a string")

        try:
            candidates = tuple(candidates)
        except TypeError as exc:
            raise TypeError("Candidates must be iterable") from exc

        prepared = []

        for candidate in candidates:
            fields = (
                "kind", "text", "term", "definition",
                "section_title", "heading_path", "block_indices",
                "source_url", "canonical_url", "score"
            )

            if any(not hasattr(candidate, field) for field in fields):
                raise TypeError("Invalid evidence candidate")

            for field in (
                "kind", "text", "term", "definition",
                "section_title", "source_url", "canonical_url"
            ):
                if not isinstance(getattr(candidate, field), str):
                    raise TypeError(f"Candidate {field} must be a string")

            if not candidate.kind.strip() or not candidate.text.strip():
                raise ValueError("Evidence kind and text are required")

            if not candidate.source_url.strip():
                raise ValueError("Evidence source URL is required")

            if not candidate.canonical_url.strip():
                raise ValueError("Evidence canonical URL is required")

            if (
                isinstance(candidate.score, bool)
                or not isinstance(candidate.score, (int, float))
                or not math.isfinite(candidate.score)
                or not 0 <= candidate.score <= 1
            ):
                raise ValueError("Invalid extraction heuristic score")

            try:
                heading_path = tuple(candidate.heading_path)
                block_indices = tuple(candidate.block_indices)
            except TypeError as exc:
                raise TypeError("Evidence location must be iterable") from exc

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
                document_id,
                document_title.strip(),
                candidate.kind,
                candidate.text,
                candidate.term,
                candidate.definition,
                candidate.section_title,
                json.dumps(heading_path),
                json.dumps(block_indices),
                candidate.source_url,
                candidate.canonical_url,
                float(candidate.score),
            ))

        transaction = (
            self.connect() if connection is None
            else nullcontext(connection)
        )
        with transaction as db:
            before = db.total_changes

            db.executemany("""
                INSERT OR IGNORE INTO evidence_records (
                    document_id, document_title, kind, text,
                    term, definition, section_title, heading_path,
                    block_indices, source_url, canonical_url,
                    extraction_score
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, prepared)

            return db.total_changes - before

    def get_for_document(self, document_id, connection=None):
        if (
            not isinstance(document_id, int)
            or isinstance(document_id, bool)
            or document_id <= 0
        ):
            raise ValueError("Invalid document ID")

        transaction = (
            self.connect() if connection is None
            else nullcontext(connection)
        )
        with transaction as db:
            rows = db.execute("""
                SELECT id, document_id, document_title, kind, text,
                       term, definition, section_title, heading_path,
                       block_indices, source_url, canonical_url,
                       extraction_score, score_type,
                       verification_status, captured_at
                FROM evidence_records
                WHERE document_id = ?
                ORDER BY id
            """, (document_id,)).fetchall()

        return [self._to_dict(row) for row in rows]

    def find_evidence(self, query, limit=10):
        if not isinstance(query, str):
            raise TypeError("Query must be a string")

        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or limit <= 0
        ):
            raise ValueError("Limit must be a positive integer")

        words = tokenize(query)
        if not words:
            return []

        with self.connect() as db:
            rows = db.execute("""
                SELECT id, document_id, document_title, kind, text,
                       term, definition, section_title, heading_path,
                       block_indices, source_url, canonical_url,
                       extraction_score, score_type,
                       verification_status, captured_at
                FROM evidence_records
                ORDER BY id
            """).fetchall()

        results = []

        for row in rows:
            item = self._to_dict(row)
            searchable = " ".join((
                item["text"],
                item["term"],
                item["definition"],
                item["section_title"],
                item["document_title"],
            ))
            matches = words & tokenize(searchable)

            if matches:
                item["match_score"] = len(matches) / len(words)
                results.append(item)

        results.sort(
            key=lambda item: (-item["match_score"], item["id"])
        )
        return results[:limit]

    def count(self):
        with self.connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM evidence_records"
            ).fetchone()[0]

    @staticmethod
    def _to_dict(row):
        return {
            "id": row[0],
            "document_id": row[1],
            "document_title": row[2],
            "kind": row[3],
            "text": row[4],
            "term": row[5],
            "definition": row[6],
            "section_title": row[7],
            "heading_path": tuple(json.loads(row[8])),
            "block_indices": tuple(json.loads(row[9])),
            "source_url": row[10],
            "canonical_url": row[11],
            "extraction_score": row[12],
            "score_type": row[13],
            "verification_status": row[14],
            "captured_at": row[15],
        }
