from contextlib import nullcontext

from database.manager import DatabaseManager
from intelligence.verification import (
    SUPPORTED,
    DISPUTED,
    UNSUPPORTED,
    INSUFFICIENT_EVIDENCE,
    VALID_STANCES,
)

VALID_STATUSES = {
    SUPPORTED,
    DISPUTED,
    UNSUPPORTED,
    INSUFFICIENT_EVIDENCE,
}


class VerificationStore:
    def __init__(self, db_path=None):
        self.database = (
            DatabaseManager(db_path)
            if db_path is not None else DatabaseManager()
        )
        self.initialize()

    def connect(self):
        return self.database.connect()

    def initialize(self):
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS verification_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    claim_id INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    rationale TEXT NOT NULL,
                    method_version TEXT NOT NULL,
                    evidence_count INTEGER NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS verification_findings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER NOT NULL,
                    evidence_id INTEGER NOT NULL,
                    stance TEXT NOT NULL,
                    source_group TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(run_id, evidence_id),
                    FOREIGN KEY(run_id) REFERENCES verification_runs(id),
                    FOREIGN KEY(evidence_id) REFERENCES evidence_records(id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_verification_claim
                ON verification_runs(claim_id)
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_verification_findings_run
                ON verification_findings(run_id)
            """)

    def save(self, claim_id, result, findings, method_version="v1",
             connection=None):
        if (
            not isinstance(claim_id, int)
            or isinstance(claim_id, bool)
            or claim_id <= 0
        ):
            raise ValueError("Claim ID must be a positive integer")

        status = getattr(result, "status", None)
        rationale = getattr(result, "rationale", None)
        evidence_count = getattr(result, "evidence_count", None)

        if not isinstance(status, str) or status not in VALID_STATUSES:
            raise ValueError("Invalid verification status")

        if not isinstance(rationale, str) or not rationale.strip():
            raise ValueError("Invalid verification rationale")

        if (
            not isinstance(evidence_count, int)
            or isinstance(evidence_count, bool)
            or evidence_count < 0
        ):
            raise ValueError("Invalid evidence count")

        if not isinstance(method_version, str) or not method_version.strip():
            raise ValueError("Invalid method version")

        try:
            findings = tuple(findings)
        except TypeError as exc:
            raise TypeError("Findings must be iterable") from exc

        prepared = []
        seen = set()

        for finding in findings:
            if not isinstance(finding, dict):
                raise TypeError("Finding must be a dictionary")

            evidence_id = finding.get("evidence_id")
            stance = finding.get("stance")
            source_group = finding.get("source_group")

            if (
                not isinstance(evidence_id, int)
                or isinstance(evidence_id, bool)
                or evidence_id <= 0
            ):
                raise ValueError("Invalid evidence ID")

            if evidence_id in seen:
                raise ValueError("Duplicate evidence ID")
            seen.add(evidence_id)

            if not isinstance(stance, str) or stance not in VALID_STANCES:
                raise ValueError("Invalid evidence stance")

            if source_group is not None and (
                not isinstance(source_group, str)
                or not source_group.strip()
            ):
                raise ValueError("Invalid source group")
            if source_group is not None:
                source_group = source_group.strip()

            prepared.append((evidence_id, stance, source_group))

        if len(prepared) != evidence_count:
            raise ValueError("Evidence count does not match findings")

        transaction = (
            self.connect() if connection is None
            else nullcontext(connection)
        )

        with transaction as db:
            if db.execute(
                "SELECT 1 FROM claims WHERE id = ?", (claim_id,)
            ).fetchone() is None:
                raise ValueError("Claim does not exist")

            for evidence_id, _, _ in prepared:
                linked = db.execute("""
                    SELECT 1 FROM claim_evidence
                    WHERE claim_id = ? AND evidence_id = ?
                """, (claim_id, evidence_id)).fetchone()

                if linked is None:
                    raise ValueError("Evidence is not linked to claim")

            cursor = db.execute("""
                INSERT INTO verification_runs(
                    claim_id, status, rationale,
                    method_version, evidence_count
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                claim_id,
                status,
                rationale,
                method_version,
                evidence_count,
            ))

            run_id = cursor.lastrowid

            db.executemany("""
                INSERT INTO verification_findings(
                    run_id, evidence_id, stance, source_group
                ) VALUES (?, ?, ?, ?)
            """, [
                (run_id, evidence_id, stance, source_group)
                for evidence_id, stance, source_group in prepared
            ])

        return run_id

    def get_history(self, claim_id):
        if (
            not isinstance(claim_id, int)
            or isinstance(claim_id, bool)
            or claim_id <= 0
        ):
            raise ValueError("Invalid claim ID")

        with self.connect() as db:
            runs = db.execute("""
                SELECT id, status, rationale, method_version,
                       evidence_count, created_at
                FROM verification_runs
                WHERE claim_id = ?
                ORDER BY id
            """, (claim_id,)).fetchall()

            history = []

            for run in runs:
                findings = db.execute("""
                    SELECT evidence_id, stance, source_group
                    FROM verification_findings
                    WHERE run_id = ?
                    ORDER BY evidence_id
                """, (run[0],)).fetchall()

                history.append({
                    "id": run[0],
                    "status": run[1],
                    "rationale": run[2],
                    "method_version": run[3],
                    "evidence_count": run[4],
                    "created_at": run[5],
                    "findings": [
                        {
                            "evidence_id": item[0],
                            "stance": item[1],
                            "source_group": item[2],
                        }
                        for item in findings
                    ],
                })

        return history

    def count_runs(self):
        with self.connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM verification_runs"
            ).fetchone()[0]

    def count_findings(self):
        with self.connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM verification_findings"
            ).fetchone()[0]
