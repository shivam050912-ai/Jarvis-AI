from config.settings import DB_PATH
from database.manager import DatabaseManager
from memory.text import tokenize

class StackMemory:
    def __init__(self, db_path=DB_PATH):
        self.database = DatabaseManager(db_path)
        self.db_path = self.database.db_path
        self.initialize()

    def connect(self):
        return self.database.connect()

    def initialize(self):
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    content TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS fact_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    content TEXT NOT NULL,
                    archived_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_fact_history_topic
                ON fact_history(topic)
            """)

    def teach(self, topic, content):
        topic = topic.strip()
        content = content.strip()

        if not topic or not content:
            raise ValueError("Topic and information cannot be empty.")

        with self.connect() as db:
            existing = db.execute(
                "SELECT content FROM facts WHERE topic = ?",
                (topic,)
            ).fetchone()

            if existing is not None and existing[0] != content:
                db.execute("""
                    INSERT INTO fact_history(topic, content)
                    VALUES(?, ?)
                """, (topic, existing[0]))

            db.execute("""
                INSERT INTO facts(topic, content)
                VALUES(?, ?)
                ON CONFLICT(topic) DO UPDATE SET
                    content = excluded.content,
                    updated_at = CURRENT_TIMESTAMP
            """, (topic, content))

    def get_history(self, topic):
        topic = topic.strip()
        if not topic:
            raise ValueError("Topic cannot be empty.")

        with self.connect() as db:
            rows = db.execute("""
                SELECT id, topic, content, archived_at
                FROM fact_history
                WHERE topic = ? COLLATE NOCASE
                ORDER BY id DESC
            """, (topic,)).fetchall()

        return [
            {
                "id": row[0],
                "topic": row[1],
                "content": row[2],
                "archived_at": row[3],
            }
            for row in rows
        ]

    def delete(self, topic):
        topic = topic.strip()
        if not topic:
            raise ValueError("Topic cannot be empty.")

        with self.connect() as db:
            result = db.execute(
                "DELETE FROM facts WHERE topic = ? COLLATE NOCASE",
                (topic,)
            )

        return result.rowcount > 0

    def find_best(self, query):
        query_words = tokenize(query)

        if not query_words:
            return None

        with self.connect() as db:
            rows = db.execute(
                "SELECT topic, content FROM facts"
            ).fetchall()

        best = None
        best_score = 0

        for topic, content in rows:
            topic_words = tokenize(topic)
            content_words = tokenize(content)

            topic_matches = len(query_words & topic_words)
            content_matches = len(query_words & content_words)

            score = topic_matches * 3 + content_matches

            q = " ".join(sorted(query_words))
            t = " ".join(sorted(topic_words))

            if q == t:
                score += 8

            if score > best_score:
                best_score = score
                best = {
                    "topic": topic,
                    "content": content,
                    "score": score
                }

        if best_score < 3:
            return None

        return best

    def list_topics(self):
        with self.connect() as db:
            rows = db.execute(
                "SELECT topic FROM facts ORDER BY topic"
            ).fetchall()

        return [row[0] for row in rows]

    def count(self):
        with self.connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM facts"
            ).fetchone()[0]
