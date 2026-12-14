"""Chaquopy adapter between the new Android interface and JARVISBrain."""
from pathlib import Path
import os

_brain = None


def initialize(private_data_dir):
    global _brain
    root = Path(private_data_dir)
    root.mkdir(parents=True, exist_ok=True)
    reports = root / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    knowledge_dir = root / "knowledge"
    knowledge_dir.mkdir(parents=True, exist_ok=True)
    database = root / "jarvis_stack.sqlite3"
    knowledge_database = knowledge_dir / "knowledge.db"

    # Set application-private paths before importing JARVIS modules.
    os.environ["JARVIS_DATA_DIR"] = str(root)
    os.environ["JARVIS_DB_PATH"] = str(database)
    os.environ["JARVIS_SEARCH_INDEX_DB_PATH"] = str(root / "jarvis_search_index.sqlite3")
    os.environ["JARVIS_KNOWLEDGE_DB_PATH"] = str(knowledge_database)
    os.environ["JARVIS_DISABLE_WIKIPEDIA"] = "1"

    from core.brain import JARVISBrain

    _brain = JARVISBrain(
        db_path=str(database),
        auto_research=True,
        report_dir=str(reports),
        wikipedia_db_path=str(knowledge_database),
    )
    return "ready"


def process(query):
    if _brain is None:
        raise RuntimeError("JARVIS core has not been initialized")
    _intent, answer = _brain.process(str(query))
    return str(answer)
