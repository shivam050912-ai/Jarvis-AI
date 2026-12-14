#!/usr/bin/env python3
"""Preflight the Termux voice prerequisites without starting a recording."""
from __future__ import annotations

import shutil

from voice.config import find_piper_model, find_vosk_model
from voice.errors import VoiceError
from voice.stt import VoskRecognizer
from voice.tts import PiperSpeaker


def main() -> int:
    print("JARVIS Termux voice preflight")
    print("-----------------------------")
    try:
        VoskRecognizer()._load_model()
        print("Vosk runtime and model: PASS")
    except Exception as error:
        print(f"Vosk runtime/model: FAIL ({error})")
        return 1

    checks = {
        "termux-microphone-record": shutil.which("termux-microphone-record"),
        "ffmpeg": shutil.which("ffmpeg"),
        "piper": shutil.which("piper"),
        "play (SoX)": shutil.which("play"),
    }
    failed = False
    for name, path in checks.items():
        print(f"{name}: {'PASS' if path else 'MISSING'}{f' ({path})' if path else ''}")
        failed = failed or not bool(path)

    try:
        PiperSpeaker().check_available()
        print("Piper model and playback configuration: PASS")
    except VoiceError as error:
        print(f"Piper model/playback configuration: FAIL ({error})")
        failed = True

    print("Vosk model:", find_vosk_model() or "not found")
    print("Piper model:", find_piper_model() or "not found")
    if failed:
        print("Preflight failed. Run: bash scripts/setup_voice_termux.sh")
        return 1
    print("Preflight passed. Start JARVIS with 'python -u main.py' and enter 'voice'.")
    print("Actual recording still depends on the Termux:API companion app and Android microphone permission.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
