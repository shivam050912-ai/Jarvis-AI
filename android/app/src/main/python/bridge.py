import glob, json, os, re, shutil, socket, sqlite3, tempfile, threading, time
from contextlib import closing

LOCK = threading.Lock()
brain = None
path = None

def _copy(src, dst):
    with closing(sqlite3.connect(src)) as a, closing(sqlite3.connect(dst)) as b:
        a.backup(b)

def _backup(tag):
    if os.path.exists(path):
        folder = os.path.join(os.path.dirname(path), "backups")
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, f"{tag}-{time.time_ns()}.db")
        try:
            _copy(path, target)
        except sqlite3.DatabaseError:
            shutil.copyfile(path, target)  # keep even a damaged file
        for old in sorted(glob.glob(os.path.join(folder, tag + "-*.db")), key=os.path.getmtime)[:-5]:
            os.remove(old)

def _db(sql, args=()):
    with closing(sqlite3.connect(path)) as db, db:
        return db.execute(sql, args).fetchall()

FIELDS = ("active", "topic", "index", "values", "reviewing", "editing")

def _save():
    state = {k: getattr(brain.learning, k) for k in FIELDS}
    state["last_topic"] = brain.last_topic
    _db("INSERT OR REPLACE INTO app_state VALUES('session',?)", (json.dumps(state),))

def _decide(text):
    """decide speed:2, cost:-1 | A: speed=5, cost=3 | B: speed=8, cost=9"""
    from intelligence.decision_engine import DecisionAlternative, DecisionCriterion
    parts = text[7:].split("|")
    criteria = []
    for item in parts[0].split(","):
        name, weight = item.split(":")
        criteria.append(DecisionCriterion(name.strip(), abs(float(weight)), float(weight) > 0))
    options = []
    for part in parts[1:]:
        name, scores = part.split(":", 1)
        pairs = (x.split("=") for x in scores.split(","))
        options.append(DecisionAlternative(name.strip(), {k.strip(): float(v) for k, v in pairs}))
    r = brain.compare_alternatives(options, criteria)
    return f"Winner: {r.winner or ', '.join(r.tied)}\n{r.rationale}\nUncertainty: {r.uncertainty}"

def _schema(target):
    """Create or migrate every JARVIS table in the database at target."""
    from intelligence.knowledge import KnowledgeBase
    from intelligence.document_store import DocumentStore
    from intelligence.evidence_store import EvidenceStore
    from intelligence.claim_store import ClaimStore
    from intelligence.verification_store import VerificationStore
    from memory.stack import StackMemory
    for store in (StackMemory, KnowledgeBase, DocumentStore, EvidenceStore,
                  ClaimStore, VerificationStore):
        store(target)
    with closing(sqlite3.connect(target)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS chat_history("
                   "id INTEGER PRIMARY KEY, who TEXT, text TEXT)")
        if "at" not in [r[1] for r in db.execute("PRAGMA table_info(chat_history)")]:
            db.execute("ALTER TABLE chat_history ADD COLUMN at INTEGER")
        db.execute("CREATE TABLE IF NOT EXISTS app_state(key TEXT PRIMARY KEY, value TEXT)")

def _start():
    global brain
    from core.brain import JARVISBrain
    _schema(path)
    new = JARVISBrain(db_path=path)
    row = _db("SELECT value FROM app_state WHERE key='session'")
    if row:
        try:
            state = json.loads(row[0][0])
            values = {k: state[k] for k in FIELDS}
            new.last_topic = state.get("last_topic")
            for k, v in values.items():
                setattr(new.learning, k, v)
        except (ValueError, KeyError, TypeError):
            pass  # unreadable session: start clean, keep all other data
    brain = new

def init(folder, version):
    with LOCK:
        _init(folder, version)

def _init(folder, version):
    global path
    if brain:
        return
    path = os.path.join(folder, "seia_stack.db")
    os.environ["JARVIS_DB_PATH"] = path
    mark = os.path.join(folder, "version")
    old = ""
    if os.path.exists(mark):
        with open(mark) as f:
            old = f.read()
    if old != version:
        _backup("update")
    _start()
    with open(mark, "w") as f:
        f.write(version)

def online():
    for host in ("en.wikipedia.org", "lite.duckduckgo.com", "www.bing.com"):
        try:
            socket.create_connection((host, 443), 4).close()
            return True
        except OSError:
            pass
    return False

def _log(who, text):
    _db("INSERT INTO chat_history(who,text,at) VALUES(?,?,?)",
        (who, text, int(time.time() * 1000)))

COMMAND = re.compile(
    r"(help|commands|hi|hello|hey|memory|show memory|list memory|time|what time is it|"
    r"who are you|explain)[.!?]*$|(decide .*\||research |recall |explain |learn |"
    r"what do you know about |teach .+=)", re.I)

HELP = ("\nresearch <question>\nexplain <topic>\n"
        "decide speed:2, cost:-1 | A: speed=5, cost=3 | B: speed=8, cost=9\n"
        "While learning: cancel, back, skip. Start an answer with = to save it as written.")

def _answer(text):
    low = text.lower().strip()
    if low.startswith("decide "):
        return _decide(text.strip())
    if low.startswith("research ") and not online():
        return ("No internet connection. Fresh research needs internet; "
                "stored memory and knowledge still work.")
    intent, answer = brain.process(text)
    if intent == "exit":
        return "Goodbye. Your data is saved; you can close the app."
    if low.rstrip(".!?") in ("help", "commands"):
        answer += HELP
    return answer

def _route(text):
    session = brain.learning
    if not session.active:
        return _answer(text)
    if text.startswith("="):
        return brain.process(text[1:].strip())[1]
    if not COMMAND.match(text.strip()):
        return _answer(text)
    paused = f"\n\n(Learning '{session.topic}' is paused, not changed. Continue answering, or type cancel.)"
    if text.lower().startswith("learn "):
        return "Finish or cancel the current lesson first." + paused
    session.active = False
    try:
        return _answer(text) + paused
    finally:
        session.active = True

def send(text):
    if brain is None:
        _start()
    _log("You", text)
    try:
        answer = _route(text.strip())
        _save()
    except Exception as error:
        answer = f"Sorry, that failed: {error}"
    _log("JARVIS", answer)
    return answer

def history():
    return json.dumps(_db("SELECT who,text,at FROM "
        "(SELECT * FROM chat_history ORDER BY id DESC LIMIT 200) ORDER BY id"))

def clear():
    _db("DELETE FROM chat_history")

def export_db(target):
    _copy(path, target)

TOKEN = re.compile(r"""'(?:''|[^'])*'|"(?:""|[^"])*"|`[^`]*`|\[[^\]]*\]|"""
                   r"""--[^\n]*|/\*.*?\*/|\w+|\S""", re.S)

def _tokens(sql):
    """SQL as tokens: no comments or spacing, names unquoted and lowercased."""
    out = []
    for t in TOKEN.findall(sql):
        if t.startswith(("--", "/*")):
            continue
        if t[0] in '"`[' and re.fullmatch(r"\w+", t[1:-1]) and out[-1:] != ["default"]:
            t = t[1:-1]
        out.append(t if t[0] in "'\"`[" else t.lower())
    return out

def _signature(kind, sql):
    """Full definition. Preserve column order because positional INSERTs depend on it."""
    tokens = [t for t in _tokens(sql) if t != ";"]
    if kind != "table":
        return " ".join(tokens)
    if "(" not in tokens:
        raise ValueError("unsupported table definition")
    start = tokens.index("(")
    depth, parts, part = 0, [], []
    for i in range(start, len(tokens)):
        t = tokens[i]
        depth += (t == "(") - (t == ")")
        if depth == 0:
            break
        if depth == 1 and t == ",":
            parts.append(" ".join(part))
            part = []
        elif i > start:
            part.append(t)
    parts.append(" ".join(part))
    options = " ".join(tokens[i + 1:]).split(" , ")
    return (" ".join(tokens[:start]), tuple(parts), tuple(sorted(options)))

def _objects(target):
    """{(type, name): signature} for every object SQLite did not create itself."""
    with closing(sqlite3.connect(target)) as db:
        rows = db.execute("SELECT type,name,tbl_name,sql FROM sqlite_master").fetchall()
    found = {}
    for kind, name, table, sql in rows:
        if name.lower().startswith("sqlite_"):
            continue
        if kind not in ("table", "index"):
            raise ValueError(f"{kind} {name} is not allowed")
        found[kind, name.lower()] = (table.lower(), _signature(kind, sql))
    return found

def _validate(staging, reference):
    with closing(sqlite3.connect(staging)) as db:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("file is damaged")
        if db.execute("PRAGMA encoding").fetchone()[0] != "UTF-8":
            raise ValueError("unsupported text encoding")
    _schema(reference)
    wanted = _objects(reference)
    before = _objects(staging)  # checked before any migration runs
    tables = {name for kind, name in before if kind == "table"}
    if not {"facts", "knowledge"} <= tables:
        raise ValueError("facts or knowledge table is missing")
    for key in before:
        if key not in wanted:
            raise ValueError(f"unexpected {key[0]} {key[1]}")
    for key, (table, _) in wanted.items():
        # Migration would silently rebuild an index removed from a table.
        if key[0] == "index" and table in tables and key not in before:
            raise ValueError(f"required index {key[1]} is missing")
    _schema(staging)  # upgrade an older Termux database (copy only)
    after = _objects(staging)
    for key in sorted(wanted.keys() | after.keys()):
        if wanted.get(key) != after.get(key):
            raise ValueError(f"{key[0]} {key[1]} does not match JARVIS")
    with closing(sqlite3.connect(staging)) as db:
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("database has broken references")

def import_db(source):
    with LOCK, tempfile.TemporaryDirectory(dir=os.path.dirname(path)) as work:
        staging = os.path.join(work, "new.db")
        previous = os.path.join(work, "old.db")
        try:
            _copy(source, staging)
            _validate(staging, os.path.join(work, "reference.db"))
        except Exception as error:
            raise ValueError(f"Import rejected: {error}. Your data was not changed.")
        _backup("import")
        shutil.copyfile(path, previous)
        os.replace(staging, path)  # atomic
        try:
            _start()
        except Exception as error:
            os.replace(previous, path)
            _start()
            raise ValueError(f"Import failed: {error}. Your previous data was restored.")
