import re
from config.settings import DB_PATH
from database.manager import DatabaseManager
from memory.text import tokenize

class KnowledgeBase:
    def __init__(self, db_path=DB_PATH):
        self.database = DatabaseManager(db_path)
        self.db_path = self.database.db_path
        self.initialize()

    def connect(self):
        return self.database.connect()

    def initialize(self):
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS knowledge (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    summary TEXT NOT NULL,
                    purpose TEXT DEFAULT '',
                    syntax TEXT DEFAULT '',
                    example TEXT DEFAULT '',
                    when_to_use TEXT DEFAULT '',
                    cautions TEXT DEFAULT '',
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    source TEXT NOT NULL DEFAULT 'legacy_unknown',
                    reviewed_at TEXT DEFAULT NULL,
                    review_status TEXT NOT NULL DEFAULT 'needs_review'
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS knowledge_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    syntax TEXT NOT NULL,
                    example TEXT NOT NULL,
                    when_to_use TEXT NOT NULL,
                    cautions TEXT NOT NULL,
                    archived_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    source TEXT NOT NULL DEFAULT 'legacy_unknown'
                )
            """)

            for table in ("knowledge", "knowledge_history"):
                columns = {
                    row[1] for row in db.execute(
                        f"PRAGMA table_info({table})"
                    ).fetchall()
                }
                if "source" not in columns:
                    db.execute(
                        f"ALTER TABLE {table} ADD COLUMN "
                        "source TEXT NOT NULL DEFAULT 'legacy_unknown'"
                    )
            columns = {
                row[1] for row in db.execute(
                    "PRAGMA table_info(knowledge)"
                ).fetchall()
            }
            if "reviewed_at" not in columns:
                db.execute(
                    "ALTER TABLE knowledge ADD COLUMN "
                    "reviewed_at TEXT DEFAULT NULL"
                )
            if "review_status" not in columns:
                db.execute(
                    "ALTER TABLE knowledge ADD COLUMN "
                    "review_status TEXT NOT NULL DEFAULT 'needs_review'"
                )
            # Earlier builds inserted a demonstration answer into every new
            # knowledge base. Remove only rows marked as code-seeded; retain
            # user-taught and verified-research knowledge.
            db.execute("DELETE FROM knowledge WHERE source = 'built_in'")
            db.execute("DELETE FROM knowledge_history WHERE source = 'built_in'")

    def seed_defaults(self):
        """Retained as a no-op for compatibility; no answer content is seeded."""
        return None

    def find(self, query):
        query_words = tokenize(query)

        if not query_words:
            return None

        with self.connect() as db:
            rows = db.execute("""
                SELECT topic, summary, purpose, syntax,
                       example, when_to_use, cautions, source
                FROM knowledge
            """).fetchall()

        best = None
        best_score = 0

        for row in rows:
            topic_words = tokenize(row[0])

            if not topic_words:
                continue

            overlap = len(query_words & topic_words)
            score = overlap / len(topic_words)

            if row[0].lower() in query.lower():
                score += 1

            if score > best_score:
                best_score = score
                best = row

        if best is None or best_score < 0.5:
            return None

        keys = (
            "topic", "summary", "purpose", "syntax",
            "example", "when_to_use", "cautions", "source"
        )

        return dict(zip(keys, best))

    def save(self, topic, summary, purpose="", syntax="",
             example="", when_to_use="", cautions="",
             source="user_taught"):

        if not topic.strip() or not summary.strip():
            raise ValueError("Topic and summary are required.")

        if source not in {"user_taught", "verified_research"}:
            raise ValueError("Invalid knowledge source.")

        with self.connect() as db:
            values = (
                topic.strip(), summary.strip(), purpose,
                syntax, example, when_to_use, cautions, source
            )
            existing = db.execute("""
                SELECT topic, summary, purpose, syntax,
                       example, when_to_use, cautions, source
                FROM knowledge WHERE topic = ?
            """, (topic.strip(),)).fetchone()

            if existing is not None and tuple(existing) != values:
                db.execute("""
                    INSERT INTO knowledge_history (
                        topic, summary, purpose, syntax,
                        example, when_to_use, cautions, source
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, tuple(existing))

            db.execute("""
                INSERT INTO knowledge (
                    topic, summary, purpose, syntax,
                    example, when_to_use, cautions, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(topic) DO UPDATE SET
                    summary = excluded.summary,
                    purpose = excluded.purpose,
                    syntax = excluded.syntax,
                    example = excluded.example,
                    when_to_use = excluded.when_to_use,
                    cautions = excluded.cautions,
                    source = excluded.source,
                    updated_at = CURRENT_TIMESTAMP,
                    reviewed_at = CASE
                        WHEN summary IS NOT excluded.summary
                          OR purpose IS NOT excluded.purpose
                          OR syntax IS NOT excluded.syntax
                          OR example IS NOT excluded.example
                          OR when_to_use IS NOT excluded.when_to_use
                          OR cautions IS NOT excluded.cautions
                          OR source IS NOT excluded.source
                        THEN NULL ELSE reviewed_at
                    END,
                    review_status = CASE
                        WHEN summary IS NOT excluded.summary
                          OR purpose IS NOT excluded.purpose
                          OR syntax IS NOT excluded.syntax
                          OR example IS NOT excluded.example
                          OR when_to_use IS NOT excluded.when_to_use
                          OR cautions IS NOT excluded.cautions
                          OR source IS NOT excluded.source
                        THEN 'needs_review' ELSE review_status
                    END
            """, values)

    def get_history(self, topic):
        topic = topic.strip()
        if not topic:
            raise ValueError("Topic is required.")

        with self.connect() as db:
            rows = db.execute("""
                SELECT id, topic, summary, purpose, syntax,
                       example, when_to_use, cautions, archived_at, source
                FROM knowledge_history
                WHERE topic = ? COLLATE NOCASE
                ORDER BY id DESC
            """, (topic,)).fetchall()

        columns = (
            "id", "topic", "summary", "purpose", "syntax",
            "example", "when_to_use", "cautions", "archived_at", "source"
        )
        return [dict(zip(columns, row)) for row in rows]

    def mark_reviewed(self, topic):
        if not isinstance(topic, str) or not topic.strip():
            raise ValueError("Topic cannot be empty.")

        with self.connect() as db:
            cursor = db.execute(
                """
                UPDATE knowledge
                SET reviewed_at = CURRENT_TIMESTAMP,
                    review_status = 'reviewed'
                WHERE topic = ?
                """,
                (topic.strip(),)
            )
            return cursor.rowcount > 0

    def get_review_status(self, topic):
        if not isinstance(topic, str) or not topic.strip():
            raise ValueError("Topic cannot be empty.")

        with self.connect() as db:
            row = db.execute(
                """
                SELECT topic, reviewed_at, review_status, updated_at
                FROM knowledge
                WHERE topic = ?
                """,
                (topic.strip(),)
            ).fetchone()

        if row is None:
            return None

        return dict(zip(
            ("topic", "reviewed_at", "review_status", "updated_at"),
            row
        ))

    def delete(self, topic):
        topic = topic.strip()
        if not topic:
            raise ValueError("Topic is required.")

        with self.connect() as db:
            result = db.execute(
                "DELETE FROM knowledge WHERE topic = ? COLLATE NOCASE",
                (topic,)
            )

        return result.rowcount > 0
