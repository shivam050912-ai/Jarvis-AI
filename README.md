# JARVIS — Local-First Search & Research Assistant

A private, modular assistant for Android/Termux. JARVIS combines local Stack Memory and retrieval with online search, page extraction, evidence analysis and optional offline push-to-talk voice.

It is a small independent research/search system, not a replica of Google's private backend or global index. It does not depend on a hosted AI model or paid AI API.

## Features

- Local SQLite Stack Memory, structured knowledge, indexed research documents and retrieval-augmented answers.
- Public-web discovery through Google, Bing, DuckDuckGo Lite, Wikipedia and Crossref scholarly-metadata connectors.
- Natural-language query understanding and bounded query expansion.
- Numbered search results with `open N` page extraction and relevance checks.
- Local corpus search with BM25/FTS5 and Android lexical fallback.
- URL normalization, cross-provider deduplication and heuristic syndicated-copy detection.
- Bounded same-host crawling with robots.txt checks, depth/page/size/time limits and DNS-pinned requests.
- Evidence extraction, claim analysis, limited verification, source comparison and downloadable `.txt` research reports.
- Optional local offline STT/TTS using Termux microphone capture, Vosk and Indian-English Piper Spicor.
- Online-first music discovery using Audius read-only search/stream endpoints, with optional Jamendo support when the owner supplies a developer client ID. Multiple matches are shown as numbered choices; Media3 provides in-app streaming, background playback, queue controls and single-track loop. Jamendo downloads are exposed only when the provider explicitly marks a track downloadable. The Termux CLI retains optional local-file playback.
- Personal Stack Memory is kept separate from public search queries.
- A JARVIS-owned offline public-knowledge cache incrementally refreshes new/edited Simple English Wikipedia pages, linked Wikidata entities and cached Crossref bibliographic records; copyrighted Crossref abstracts are excluded and the legacy `~/SEIA` database remains read-only.
- Voice synthesis strips source lists, URLs, citations and research-status metadata while leaving the on-screen answer and citations intact.
- Explicit-online failures fall back to available local knowledge stores and always return a non-empty, honest answer when no evidence is found.

## Android app (JARVIS 7.0.5-dev)

The `android/` project embeds the Python Brain with Chaquopy and uses AndroidX Media3 ExoPlayer/MediaSession for in-app streaming. It includes text commands, push-to-talk using the device speech recognizer with an offline preference, Android text-to-speech, media notification controls, numbered song selection, single-track loop, provider-authorized Jamendo downloads, research TXT export and a persisted five-day knowledge refresh job. The device speech service may still require a supported system recognition engine; offline recognition availability varies by device.

The Android app targets Android 16 (API 36) and uses edge-to-edge layout with safe system-bar insets. Voice recognition stays locked through final-result delivery and safely ignores callbacks from cancelled recognizer sessions. Build the debug APK from the `android/` folder using Gradle 8.13, JDK 17 and Android SDK 36:

```bash
gradle --no-daemon assembleDebug
```

Every push and pull request runs the Android APK workflow. Before compilation, CI verifies the Android toolchain and Python source mirror, then runs both Python regression suites. A successful workflow verifies the debug APK signature and alignment, then uploads the installable APK plus SHA-256 as a 30-day Actions artifact. See `GITHUB_UPLOAD.md` for repository upload and artifact download steps, and `ANDROID_RELEASE_CHECKLIST.md` for the release/device smoke-test checklist. The local build output is `android/app/build/outputs/apk/debug/app-debug.apk`.

## Requirements

- Python 3.10 or newer.
- `requests` (see `requirements.txt`).
- Internet for current web search and first-time optional voice-model downloads.
- Android/Termux is the primary target. Text mode also runs on supported desktop Python environments.

## Quick start

```bash
python -m pip install -r requirements.txt
python -u main.py
```

For Android/Termux-specific setup, see [`TERMUX_INSTALLATION.md`](TERMUX_INSTALLATION.md). The optional public-knowledge cache can refresh automatically about every five days after the one-time Termux:API setup; see [`KNOWLEDGE_DATABASE_AND_AUTO_UPDATE.md`](KNOWLEDGE_DATABASE_AND_AUTO_UPDATE.md).

## Commands

```text
search photosynthesis
open 1
search local photosynthesis
research compare Python and Java
index status
refresh index
save report
```

Natural-language questions can include `:online`, `:deep`, `:short` and `:long`. Enter `help` inside JARVIS for the current command list.

## Offline voice on Termux

Install the Termux:API companion app from the same source as Termux, grant microphone permission, then run:

```bash
bash scripts/setup_voice_termux.sh
python scripts/check_voice_termux.py
python -u main.py
```

Enter `voice` to start manually activated push-to-talk. In text or voice mode, use `play music`, `play <song name>`, `pause music`, `resume music`, `next song`, `previous song` and `stop music` for online music in the Android app. In the Termux CLI, use `play local music` or `play local <song name>` for local playback. Run `termux-setup-storage` if needed so JARVIS can access the phone Music folder. Press Enter to record, speak, and press Enter again to stop. JARVIS displays the transcription, processes it through the same brain as text mode, and speaks the answer. Type `text` to leave voice mode. There is no always-listening wake-word engine.

The setup installs/reuses the Termux-compatible Vosk runtime, Vosk model, Piper CLI and Spicor voice. First-time downloads need internet; inference is local afterward. See [`voice/README.md`](voice/README.md) for model discovery, environment variables, licenses and troubleshooting.

## Run the tests

```bash
bash scripts/run_tests.sh
```

For pytest as well:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The GitHub Actions workflow runs compilation, unittest, pytest and Termux setup-script syntax checks on each push and pull request. Voice unit tests mock the microphone/audio devices. A real Android recording is still required to validate device permission, captured audio and speech recognition quality.

## Data and privacy

- Local Stack Memory and the research index are stored in SQLite on the device.
- The source repository contains no personal databases, legacy encyclopedia corpus, model weights, downloaded recordings, API credentials or runtime cache.
- Personal Stack Memory is not sent to public search providers.
- Use `.gitignore` to keep local DBs, voice models and audio artifacts out of Git commits.

## Known limitations

- Search provider access can be rate-limited or change without notice.
- Ranking is deterministic and primarily lexical/extractive; this is not neural semantic ranking or a web-scale global index.
- Broad JavaScript-rendered sites, PDF/image extraction and complete multilingual processing are not implemented.
- Evidence verification is limited and does not establish that a source is authoritative.
- The 100-query manual-review suite requires human judgments; no fixed accuracy percentage is claimed.
- Voice transcription quality depends on accent, environment and the default small US-English Vosk model.
- The GitHub workflow produces a debug-signed APK for personal installation; a separately signed production release requires a private signing key and GitHub secrets, which must never be committed to this repository. A real-device check is still needed for microphone permissions, speech recognition, media notifications and provider-specific downloads. No always-listening wake-word service is included.

## Release and repository information

- Build 06 is the locked stable baseline and remains unchanged.
- This repository package is JARVIS 7.0.3, extending the verified Build 07.4 source while preserving its research, knowledge, voice and Termux capabilities.
- See `JARVIS_7_0_3_RELEASE_NOTES.md`, `android/README.md`, `KNOWLEDGE_DATABASE_AND_AUTO_UPDATE.md`, `BUILD_07_3_VERIFICATION.txt` and `GITHUB_UPLOAD.md`.
- Project licensing has not yet been declared; see `LICENSE_STATUS.md` before making the repository public or accepting contributions.
