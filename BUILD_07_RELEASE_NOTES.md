# JARVIS Search Engine Build 07 — Offline Voice Integration

Build 07 is based on the unchanged Build 06 archive and adds optional offline speech input/output for Android Termux.

## What is new

- Push-to-talk voice mode available through `voice` or `python main.py --voice`.
- Termux:API microphone recording, FFmpeg conversion to mono 16 kHz PCM, and offline Vosk recognition.
- Piper Termux CLI with the Indian-English Spicor voice model and SoX playback.
- A Termux setup script to install audio utilities, fetch the Piper CLI package, and download voice models.
- Legacy-model and Piper-engine discovery so existing Vosk, Spicor and Piper assets under common `~/SEIA` locations can be reused without duplicate downloads.
- Temporary recording cleanup, explicit setup diagnostics, configurable paths and recording length.
- New automated tests for voice configuration, audio capture workflow, transcription adapter, TTS pipeline and CLI integration.
- Generic spoken-arithmetic handling for number words and operators (for example, “what will we four plus six”).
- Fixed broad personal-query classification so ordinary questions containing “we/our” are not mistaken for private memory requests; explicit personal-memory phrases remain protected.

## What is preserved

- All Build 06 search, research, memory, reasoning and text-mode code remains the base.
- JARVIS core continues to receive recognized speech only as ordinary text through `JARVISBrain.process()`.
- No database schema or data path changed. The voice models live under `~/.local/share/jarvis/voice/models` by default.
- The legacy `~/SEIA/database/seia.db` and unrelated projects are not included or modified.
- Voice modules are optional; the text-only CLI still works when audio tools or models are not installed.

## Setup and use

Read `voice/README.md`, then run `bash scripts/setup_voice_termux.sh` on a 64-bit ARM Termux installation with the Termux:API companion app installed and microphone permission granted. Start JARVIS and type `voice`. Voice mode is manually activated push-to-talk; it does not keep the microphone open for a wake word.

## Validation boundary

Automated tests mock the microphone, recognition engine, Piper process and playback device. They verify module behavior and integration but cannot prove the real device microphone, Android permissions, native Piper binary, audio playback, speech recognition quality or response latency. Those must be verified on the target Termux phone. No STT word-accuracy guarantee is made.
