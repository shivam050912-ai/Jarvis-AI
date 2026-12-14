"""Python entry point used by the native JARVIS Android application."""
from __future__ import annotations

import os
from pathlib import Path

_brain = None
_music = None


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
    if str(jamendo_client_id or "").strip():
        os.environ["JARVIS_JAMENDO_CLIENT_ID"] = str(jamendo_client_id).strip()

    global _brain, _music
    from core.brain import JARVISBrain
    from music import MusicPlayer
    from music.android_backend import AndroidMedia3Backend

    _brain = JARVISBrain(report_dir=report_dir)
    _music = MusicPlayer(playback_backend=AndroidMedia3Backend())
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
