# JARVIS — Android/Termux Installation

This source package targets Android/Termux first. Keep the extracted preview separate from any existing working JARVIS directory until local tests and device checks pass. It does not contain or overwrite user databases or the legacy `~/SEIA` encyclopedia.

## 1. Install system prerequisites

Install Termux and the Termux:API companion app from the same distribution source. Open Termux, then extract this source ZIP and enter its `JARVIS` directory.

```bash
pkg update -y
pkg install -y python git curl unzip
python -m pip install -r requirements.txt
python -m compileall -q .
```

## 2. Run JARVIS in text mode

```bash
python -u main.py
```

Enter `help` to see the CLI commands. The core text/research interface does not need voice dependencies.

## 3. Install offline STT and TTS

Grant microphone permission to the Termux:API companion app, then run:

```bash
bash scripts/setup_voice_termux.sh
```

The setup script is for 64-bit ARM Termux. It installs the Termux audio utilities and `espeak`, checks/installs the Android-compatible `vosk-termux` runtime, installs or reuses the Termux Piper CLI, and downloads/reuses the Vosk English model and Indian-English Spicor ONNX voice. The model assets are kept in `~/.local/share/jarvis/voice/models` unless an existing `~/SEIA` model is detected. Existing legacy models are read and reused, not moved or modified.

Verify prerequisites:

```bash
python scripts/check_voice_termux.py
```

Then run `python -u main.py`, enter `voice`, press Enter to record, speak, and press Enter again to stop. The default recording ceiling is 15 seconds. See `voice/README.md` for troubleshooting and path overrides.

The `termux-api` package alone is not the Android companion app; both the app and package are required. The Android permission dialog may appear when microphone capture starts.

## 4. Automatic public-knowledge updates

Install the Termux:API companion app from the same source as Termux, then run this one-time setup:

```bash
pkg install -y termux-api
bash scripts/setup_knowledge_updates_termux.sh
```

This creates a JARVIS-owned cache at `~/.local/share/jarvis/knowledge/knowledge.db`, performs an initial 20-day catch-up, then registers an Android JobScheduler task for an approximately five-day refresh. New and edited Simple English Wikipedia pages are added to the cache; linked Wikidata English labels, descriptions and aliases are stored as a second structured source. Existing `~/SEIA/database/seia.db` remains read-only and is never updated or overwritten.

Successful runs show a `JARVIS — DB updated` notification when Termux:API notifications are available. Android can delay scheduled jobs because of Doze, battery policy, force-stop state or network availability; the interval is not an exact wall-clock guarantee. See [`KNOWLEDGE_DATABASE_AND_AUTO_UPDATE.md`](KNOWLEDGE_DATABASE_AND_AUTO_UPDATE.md). On Android versions requiring notification permission, allow notifications for Termux:API once in Android settings.

To disable only the scheduled job, run `bash scripts/disable_knowledge_updates_termux.sh`. This leaves the cache and backups intact.

## 5. Tests

```bash
bash scripts/run_tests.sh
```

For the pytest runner as well, install `python -m pip install -r requirements-dev.txt` first. Automated voice tests use mocks; only a real device recording verifies microphone permission and end-to-end recognition.

## 6. Data, privacy and limitations

- JARVIS Stack Memory and research indexes are local SQLite files and are ignored by Git.
- Personal Stack Memory is not included in public searches.
- The package does not include a database, credentials, voice model, generated recordings or caches.
- Voice runs locally after model/runtime installation. First-time downloads need internet.
- Public search providers can rate-limit or change HTML; search tests are not a live search-accuracy guarantee.
- This package is a Termux CLI build, not an Android APK. APK-specific UI, permissions, audio focus and lifecycle are not provided here.
- Review third-party code/model licenses before repackaging any external runtime or voice model.
