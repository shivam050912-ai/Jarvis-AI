import json, os, re, sqlite3, sys, tempfile, unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "android/app/src/main"
sys.path.insert(0, str(APP / "python"))
import bridge


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.restart()

    def tearDown(self):
        bridge.brain = None
        self.tmp.cleanup()

    def restart(self):
        bridge.brain = None
        bridge.init(self.dir, "t")

    def export(self):
        target = os.path.join(self.dir, "export.db")
        bridge.export_db(target)
        return target

    def sql(self, file, script):
        with closing(sqlite3.connect(file)) as db:
            db.executescript(script)

    def rejected(self, file):
        with self.assertRaisesRegex(ValueError, "not changed"):
            bridge.import_db(file)
        self.assertIn("blue", bridge.send("what is sky"))
        bridge.send("teach grass = green")

    def test_chat_and_persistence(self):
        self.assertIn("Hello", bridge.send("hello"))
        self.assertIn("0.2.3", bridge.send("who are you"))
        bridge.send("teach sky = blue")
        self.restart()
        self.assertIn("blue", bridge.send("what is sky"))
        self.assertTrue(json.loads(bridge.history()))

    def test_learning_commands_and_recovery(self):
        bridge.send("learn gravity")
        commands = ["help", "decide a:1 | X: a=1 | Y: a=2", "show memory", "teach x = y", "learn other"]
        for answered in range(6):
            for command in commands:
                self.assertIn("paused", bridge.send(command))
            self.assertEqual((bridge.brain.learning.index, bridge.brain.learning.topic), (answered, "gravity"))
            self.restart()
            bridge.send("a force" if answered == 0 else "skip")
        self.assertTrue(bridge.brain.learning.reviewing)
        self.assertIn("paused", bridge.send("help"))
        bridge.send("save")
        self.assertIn("a force", bridge.send("what is gravity"))

    def test_literal_answer_and_exit(self):
        bridge.send("learn study")
        bridge.send("=Research is careful study")
        self.assertEqual(bridge.brain.learning.index, 1)
        self.assertIn("cancelled", bridge.send("cancel").lower())
        self.assertIn("close the app", bridge.send("exit"))

    def test_decide_and_errors(self):
        self.assertIn("Winner: B", bridge.send("decide a:1 | A: a=1 | B: a=2"))
        self.assertIn("failed", bridge.send("decide nonsense |"))

    def test_offline(self):
        with mock.patch.object(bridge, "online", return_value=False):
            self.assertIn("No internet", bridge.send("research python"))

    def test_bad_imports_keep_data(self):
        bridge.send("teach sky = blue")
        bad = os.path.join(self.dir, "bad.db")
        Path(bad).write_bytes(b"junk" * 500)
        self.rejected(bad)
        self.sql(bad := os.path.join(self.dir, "partial.db"), "CREATE TABLE facts(topic TEXT, content TEXT)")
        self.rejected(bad)
        for script in (
            "ALTER TABLE documents DROP COLUMN description",
            "DROP TABLE facts; CREATE TABLE facts(id INTEGER PRIMARY KEY, topic TEXT, content TEXT, created_at TEXT, updated_at TEXT)",
            "CREATE TRIGGER t AFTER INSERT ON facts BEGIN DELETE FROM knowledge; END",
        ):
            file = self.export()
            self.sql(file, script)
            self.rejected(file)
        data = Path(self.export()).read_bytes()
        Path(bad).write_bytes(data[: len(data) // 2])
        self.rejected(bad)

    def test_good_and_failed_replacement(self):
        bridge.send("teach sky = blue")
        file = self.export()
        bridge.send("teach sky = grey")
        with mock.patch.object(bridge.os, "replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                bridge.import_db(file)
        self.assertIn("grey", bridge.send("what is sky"))
        real, calls = bridge._start, []

        def fail_once():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("boom")
            real()

        with mock.patch.object(bridge, "_start", fail_once):
            with self.assertRaisesRegex(ValueError, "restored"):
                bridge.import_db(file)
        self.assertIn("grey", bridge.send("what is sky"))
        bridge.import_db(file)
        self.assertIn("blue", bridge.send("what is sky"))
        self.assertIsNotNone(bridge.brain.knowledge.find("HTML div tag"))

    def test_old_termux_database(self):
        old = os.path.join(self.dir, "old.db")
        from memory.stack import StackMemory
        from intelligence.knowledge import KnowledgeBase
        StackMemory(old).teach("sky", "blue")
        KnowledgeBase(old)
        bridge.import_db(old)
        self.assertIn("blue", bridge.send("what is sky"))

    def rebuild(self, table, old, new, suffix=""):
        """Export, then recreate one table with a changed definition, keeping data."""
        file = self.export()
        with closing(sqlite3.connect(file)) as db, db:
            query = "SELECT sql FROM sqlite_master WHERE tbl_name=? AND sql IS NOT NULL ORDER BY type DESC"
            sql, *indexes = [r[0] for r in db.execute(query, (table,))]
            self.assertIn(old, sql)
            changed = sql.replace(old, new, 1) + suffix
            db.execute("PRAGMA legacy_alter_table=ON")
            db.execute(f"ALTER TABLE {table} RENAME TO previous")
            db.execute(changed)
            names = ",".join(r[1] for r in db.execute("PRAGMA table_info(previous)"))
            db.execute(f"INSERT INTO {table}({names}) SELECT {names} FROM previous")
            db.execute("DROP TABLE previous")
            for index in indexes:
                db.execute(index)
        return file

    def test_unchanged_rebuild_is_accepted(self):
        bridge.send("teach sky = blue")
        bridge.import_db(self.rebuild("facts", "CREATE", "CREATE"))
        self.assertIn("blue", bridge.send("what is sky"))

    def test_structural_changes_are_rejected(self):
        bridge.send("teach sky = blue")
        cases = [
            ("facts", " AUTOINCREMENT", ""),
            ("facts", "PRIMARY KEY AUTOINCREMENT", ""),
            ("facts", "UNIQUE COLLATE NOCASE", "COLLATE NOCASE"),
            ("facts", "COLLATE NOCASE", "COLLATE BINARY"),
            ("facts", "content TEXT NOT NULL", "content TEXT NOT NULL CHECK(length(content) < 2000)"),
            ("facts", "content TEXT NOT NULL", "content TEXT"),
            ("facts", "DEFAULT CURRENT_TIMESTAMP", "DEFAULT 'x'"),
            ("facts", "content TEXT NOT NULL", "content TEXT NOT NULL, extra TEXT AS (content)"),
            ("facts", "CREATE", "CREATE", " STRICT"),
            ("claim_evidence", "REFERENCES claims(id)", "REFERENCES claims(id) ON DELETE CASCADE"),
            ("app_state", "value TEXT)", "value TEXT) WITHOUT ROWID"),
        ]
        for case in cases:
            with self.subTest(case=case):
                if "STRICT" in case[-1] and sqlite3.sqlite_version_info < (3, 37):
                    continue
                try:
                    file = self.rebuild(*case)
                except sqlite3.OperationalError:
                    self.assertIn("STRICT", case[-1])
                    continue
                self.rejected(file)

    def test_index_changes_are_rejected(self):
        bridge.send("teach sky = blue")
        drop = "DROP INDEX idx_fact_history_topic"
        for script in (
            drop,
            drop + "; CREATE INDEX idx_fact_history_topic ON fact_history(content)",
            drop + "; CREATE UNIQUE INDEX idx_fact_history_topic ON fact_history(topic)",
            "CREATE INDEX extra ON facts(content)",
            "CREATE TABLE extra(x)",
            "CREATE VIEW v AS SELECT 1",
        ):
            with self.subTest(script=script):
                file = self.export()
                self.sql(file, script)
                self.rejected(file)

    def test_column_order_changes_are_rejected(self):
        bridge.send("teach sky = blue")
        file = self.export()
        with closing(sqlite3.connect(file)) as db, db:
            db.execute("ALTER TABLE app_state RENAME TO app_state_old")
            db.execute("CREATE TABLE app_state(value TEXT, key TEXT PRIMARY KEY)")
            db.execute("INSERT INTO app_state(value, key) SELECT value, key FROM app_state_old")
            db.execute("DROP TABLE app_state_old")
        self.rejected(file)

        a = bridge._signature("table", "CREATE TABLE t(key TEXT PRIMARY KEY, value TEXT)")
        b = bridge._signature("table", "CREATE TABLE t(value TEXT, key TEXT PRIMARY KEY)")
        self.assertNotEqual(a, b)

    def test_changed_check_is_detected(self):
        a = bridge._signature("table", "CREATE TABLE t(x CHECK(x > 0))")
        b = bridge._signature("table", "CREATE TABLE t(x CHECK(x > 1))")
        self.assertNotEqual(a, b)
        self.assertEqual(a, bridge._signature("table", 'CREATE TABLE "t" ( x check (x>0) ) -- note'))

    def test_import_preserves_all_data(self):
        bridge.send("teach sky = blue")
        bridge.send("teach sky = azure")
        bridge.brain.knowledge.save("gravity", "a force")
        file = self.export()
        query = ("SELECT 'f',topic,content FROM facts UNION ALL SELECT 'h',topic,content FROM fact_history "
                 "UNION ALL SELECT 'k',topic,summary FROM knowledge")
        before = bridge._db(query)
        bridge.send("teach sky = grey")
        bridge.import_db(file)
        self.assertEqual(bridge._db(query), before)


class ConfigTest(unittest.TestCase):
    def test_privacy(self):
        manifest = (APP / "AndroidManifest.xml").read_text()
        self.assertIn('allowBackup="false"', manifest)
        self.assertIn("dataExtractionRules", manifest)
        rules = (APP / "res/xml/extraction_rules.xml").read_text()
        self.assertEqual(rules.count("<exclude"), 10)

    def test_versions(self):
        from config.settings import VERSION
        gradle = (ROOT / "android/app/build.gradle").read_text()
        self.assertEqual(re.search(r"versionName '(.+)'", gradle)[1], VERSION)
        for name in ("README.md", "BUILD_ANDROID.md", ".github/workflows/apk.yml"):
            self.assertIn(VERSION, (ROOT / name).read_text())
