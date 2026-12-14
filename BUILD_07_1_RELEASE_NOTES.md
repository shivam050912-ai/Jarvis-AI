# JARVIS Build 07.1 — GitHub-ready Termux Voice Package

Build 07.1 is a clean source package based on the separate Build 07 voice build and its STT compatibility patch.

## Included

- Existing JARVIS search, research, evidence, reasoning, local memory and CLI source from Build 07.
- Offline push-to-talk voice interface.
- Vosk runtime selection: upstream `vosk` or Android `vosk_termux` (pinned to 0.0.2 for reproducibility; third-party beta package).
- Termux setup that installs `espeak` (the available Termux package name) and installs the `vosk-termux` adapter when needed.
- Automatic reuse of the old SEIA Vosk model and Spicor ONNX/JSON voice pair, without moving or changing those files.
- Model/runtime preflight script and test runner.
- GitHub Actions CI, `.gitignore`, contribution and repository publishing instructions.
- Updated setup, privacy, licensing and device-validation documentation.

## Changes from the previous Build 07 source

- Applied the STT fallback patch from Build 07.1.
- Removed the unavailable `espeak-ng` package request from the Termux setup script.
- Added automatic Termux Vosk adapter installation and API verification.
- Added tests for upstream Vosk priority and Termux fallback.
- Added GitHub CI, repository metadata and local validation helpers.

## Preserved

- Build 06 locked baseline archive and its recorded SHA-256.
- JARVIS text/search behavior outside the Build 07 changes.
- No personal SQLite DB, user memory, legacy encyclopedia DB, external voice model, recording, credential or unrelated project is packaged.
