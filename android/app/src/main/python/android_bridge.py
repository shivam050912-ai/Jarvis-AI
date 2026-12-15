"""Python entry point used by the native JARVIS Android application."""
from __future__ import annotations

import os
from pathlib import Path

_brain = None
_music = None
_app_data_dir = None
_initialized_client_id = None


def initialize(app_data_dir: str, jamendo_client_id: str = "") -> str:
    """Initialize private databases before importing modules that read settings."""
    root = Path(app_data_dir).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["JARVIS_DB_PATH"] = str(root / "seia_stack.db")
    os.environ["JARVIS_DATA_DIR"] = str(root / "data")
    os.environ["JARVIS_KNOWLEDGE_DB_PATH"] = str(root / "data" / "knowledge" / "knowledge.db")
    report_dir = root / "data" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    os.environ["JARVIS_REPORT_DIR"] = str(report_dir)
    os.environ["JARVIS_JAMENDO_CLIENT_ID"] = str(jamendo_client_id or "").strip()

    client_id = str(jamendo_client_id or "").strip()
    resolved_root = str(root.resolve())

    global _brain, _music, _app_data_dir, _initialized_client_id
    if (
        _brain is not None
        and _music is not None
        and _app_data_dir == resolved_root
        and _initialized_client_id == client_id
    ):
        return "JARVIS 7.0.3 is ready. Existing session context has been preserved."

    from core.brain import JARVISBrain
    from music import MusicPlayer
    from music.android_backend import AndroidMedia3Backend

    _brain = JARVISBrain(report_dir=report_dir)
    _music = MusicPlayer(playback_backend=AndroidMedia3Backend())
    _app_data_dir = resolved_root
    _initialized_client_id = client_id
    return "JARVIS 7.0.3 is ready. Online music streaming is built in."


def process(user_text: str) -> str:
    """Handle one text/voice command using the same Brain and music router."""
    if _brain is None or _music is None:
        raise RuntimeError("JARVIS has not been initialized")
    text = str(user_text or "").strip()
    if not text:
        return "Please enter a question or command."
    handled, music_answer = _music.handle(text)
    if handled:
        return music_answer
    _intent, answer = _brain.process(text)
    return str(answer)


def get_last_report_text() -> str:
    """Return the latest research report for Android's Storage Access Framework export."""
    if _brain is None:
        return ""
    return str(getattr(_brain, "last_research_report_text", "") or "")


def speech_text(answer: str) -> str:
    """Return only answer prose for Android TTS, omitting source metadata."""
    from voice.tts import prepare_speech_text
    return prepare_speech_text(str(answer or ""))


def refresh_knowledge() -> str:
    """Run the existing incremental knowledge refresh from Android WorkManager."""
    from tools.update_simple_wikipedia import main as update_main
    result = update_main(["--scheduled"])
    if result != 0:
        raise RuntimeError(f"Knowledge refresh failed with exit code {result}")
    return "DB updated"


def get_library_items() -> str:
    """Return real saved memory, knowledge and research-document metadata as JSON."""
    import json

    if _brain is None:
        raise RuntimeError("JARVIS has not been initialized")

    items = []
    with _brain.memory.connect() as db:
        rows = db.execute(
            "SELECT topic, content, updated_at FROM facts ORDER BY updated_at DESC LIMIT 100"
        ).fetchall()
    for topic, content, updated_at in rows:
        items.append({
            "title": str(topic), "detail": str(content),
            "category": "Stack Memory", "source": str(updated_at or "")
        })

    with _brain.knowledge.connect() as db:
        rows = db.execute(
            "SELECT topic, summary, source, updated_at FROM knowledge "
            "ORDER BY updated_at DESC LIMIT 100"
        ).fetchall()
    for topic, summary, source, updated_at in rows:
        items.append({
            "title": str(topic), "detail": str(summary),
            "category": "Knowledge", "source": str(source or updated_at or "")
        })

    with _brain.document_store.connect() as db:
        rows = db.execute(
            "SELECT title, description, source_url, updated_at FROM documents "
            "ORDER BY updated_at DESC LIMIT 100"
        ).fetchall()
    for title, description, source_url, updated_at in rows:
        items.append({
            "title": str(title), "detail": str(description or source_url),
            "category": "Research", "source": str(source_url or updated_at or "")
        })

    counts = {
        "memory": len([item for item in items if item["category"] == "Stack Memory"]),
        "knowledge": len([item for item in items if item["category"] == "Knowledge"]),
        "research": len([item for item in items if item["category"] == "Research"]),
    }
    return json.dumps({"items": items, "counts": counts}, ensure_ascii=False)


def set_auto_research(enabled: bool) -> bool:
    """Toggle the existing Brain's automatic online-research fallback."""
    if _brain is None:
        raise RuntimeError("JARVIS has not been initialized")
    _brain.auto_research = bool(enabled)
    return _brain.auto_research
