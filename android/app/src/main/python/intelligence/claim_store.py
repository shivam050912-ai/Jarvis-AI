from contextlib import nullcontext

from database.manager import DatabaseManager
from intelligence.claims import ClaimNormalizer


class ClaimStore:
    def __init__(self, db_path=None, normalizer=None):
        self.database = (
            DatabaseManager(db_path)
            if db_path is not None else DatabaseManager()
        )
        self.normalizer = (
            normalizer if normalizer is not None else ClaimNormalizer()
        )
        self.initialize()

    def connect(self):
        return self.database.connect()

    def initialize(self):
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS claims (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    normalized_text TEXT NOT NULL,
                    fingerprint TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS claim_evidence (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    claim_id INTEGER NOT NULL,
                    evidence_id INTEGER NOT NULL,
                    linked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(claim_id, evidence_id),
                    FOREIGN KEY(claim_id) REFERENCES claims(id),
                    FOREIGN KEY(evidence_id) REFERENCES evidence_records(id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_claim_evidence_claim
                ON claim_evidence(claim_id)
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_claim_evidence_evidence
                ON claim_evidence(evidence_id)
            """)

    def link_evidence(self, evidence_records, connection=None):
        records = tuple(evidence_records)
        transaction = (
            self.connect() if connection is None
            else nullcontext(connection)
        )
        linked = 0

        with transaction as db:
            for record in records:
                if not isinstance(record, dict):
                    raise TypeError("Evidence record must be a dictionary")

                evidence_id = record.get("id")
                text = record.get("text")

                if (
                    not isinstance(evidence_id, int)
                    or isinstance(evidence_id, bool)
                    or evidence_id <= 0
                ):
                    raise ValueError("Invalid evidence ID")

                exists = db.execute(
                    "SELECT 1 FROM evidence_records WHERE id = ?",
                    (evidence_id,),
                ).fetchone()

                if exists is None:
                    raise ValueError("Evidence record does not exist")

                claim = self.normalizer.normalize(text)

                db.execute("""
                    INSERT OR IGNORE INTO claims(
                        normalized_text, fingerprint
                    ) VALUES (?, ?)
                """, (claim.normalized_text, claim.fingerprint))

                row = db.execute(
                    "SELECT id FROM claims WHERE fingerprint = ?",
                    (claim.fingerprint,),
                ).fetchone()

                before = db.total_changes
                db.execute("""
                    INSERT OR IGNORE INTO claim_evidence(
                        claim_id, evidence_id
                    ) VALUES (?, ?)
                """, (row[0], evidence_id))
                linked += db.total_changes - before

        return linked

    def find_claim(self, text):
        claim = self.normalizer.normalize(text)

        with self.connect() as db:
            row = db.execute("""
                SELECT id, normalized_text, fingerprint, created_at
                FROM claims WHERE fingerprint = ?
            """, (claim.fingerprint,)).fetchone()

            if row is None:
                return None

            evidence = db.execute("""
                SELECT e.id, e.text, e.source_url, e.canonical_url,
                       e.document_title, e.verification_status
                FROM claim_evidence ce
                JOIN evidence_records e ON e.id = ce.evidence_id
                WHERE ce.claim_id = ?
                ORDER BY e.id
            """, (row[0],)).fetchall()

        return {
            "id": row[0],
            "normalized_text": row[1],
            "fingerprint": row[2],
            "created_at": row[3],
            "evidence": [
                {
                    "id": item[0],
                    "text": item[1],
                    "source_url": item[2],
                    "canonical_url": item[3],
                    "document_title": item[4],
                    "verification_status": item[5],
                }
                for item in evidence
            ],
        }

    def count(self):
        with self.connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM claims"
            ).fetchone()[0]

    def count_links(self):
        with self.connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM claim_evidence"
            ).fetchone()[0]
