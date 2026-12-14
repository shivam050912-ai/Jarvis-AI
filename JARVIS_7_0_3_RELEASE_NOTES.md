# JARVIS 7.0.3 — Release Notes

## Release focus

JARVIS 7.0.3 preserves the full Build 07.4 Python/Termux project and adds a native Android application source module with an embedded online audio player.

## Added

- Native Android app source under `android/`.
- Python Brain integration through Chaquopy, using the same core modules and SQLite stores as the Termux project.
- Built-in AndroidX Media3 ExoPlayer and MediaSession service. End users do not need MPV, VLC, or another player app.
- Online-first song search using the Audius read-only REST catalogue; optional Jamendo search can be enabled with an owner-provided developer client ID.
- Streaming queue and playback controls: play, pause, resume, next, previous, stop and current-track loop.
- Numbered music choices when a search returns multiple tracks; no surprise auto-play for ambiguous results.
- Android media notification / system media controls through MediaSession.
- No intentional audio-file download or persistent song-file storage. The player streams the provider's HTTPS URL.
- Android text UI, push-to-talk using the installed Android speech-recognition service with an offline preference, and Android TextToSpeech.
- Android speech output reuses `prepare_speech_text`, which strips citations, URLs and source metadata before speaking.
- Android document-picker export for the latest downloadable `.txt` research report.
- Persisted Android five-day knowledge refresh job with a separate initial catch-up job and a `DB updated` notification after success.
- GitHub Actions workflow provisions Android SDK 36 and Gradle 8.13, builds the debug APK and publishes it as a workflow artifact; `v*` tags also attach it to a GitHub Release.

## Preserved

- All existing Build 07.4 Python modules, Termux CLI, voice setup, research/search pipeline, local Stack Memory, public-knowledge updater, tests, documentation and legacy local-file music controls.
- Build 06 lock file and release history.
- The user's actual Termux directories and `~/SEIA` database are not touched by this archive.

## Music catalogue limitations

- Audius is the default catalogue. Jamendo is optional and requires a developer client ID.
- These catalogues do not guarantee that every commercial or Bollywood release is available. A missing catalogue result is reported honestly; JARVIS does not scrape or extract audio from third-party video platforms.
- Music availability, territory restrictions, provider rate limits and stream availability are controlled by the provider.
- The Termux CLI can search online tracks but cannot play remote stream URLs through `termux-media-player`; the embedded Media3 player is part of the Android app. Explicit local playback remains available in Termux.

## Verification

- Python unittest: 785 tests passed with ResourceWarning treated as an error.
- Python pytest: 785 passed, including 91 subtests.
- Android music regression tests: 7 passed for numbered selection and loop controls.
- Python compilation and embedded Android Python import smoke test: passed.
- Python compilation: passed.
- Shell script syntax (`bash -n`): passed.
- ZIP archive integrity: verified when packaged.

## Build status and outstanding device checks

The Android source project and GitHub Actions workflow are included. An APK cannot be compiled in this authoring runtime because Android SDK and Gradle are unavailable here. GitHub Actions is configured to build the debug APK automatically on pushes to `main` and to attach it to tagged releases. After the first successful CI build, install and test on a real Android device:

- first launch and local Brain initialization;
- microphone permission and speech recognition (offline behavior depends on the installed recognition service);
- speech output and answer-only cleanup;
- Audius search and actual stream playback;
- background/lock-screen media controls and audio focus;
- five-day knowledge refresh and notification permission;
- app storage, data backup and restore.

The Android app currently uses Android's installed speech-recognition service and Android TextToSpeech. The existing Termux Vosk/Piper Spicor integrations remain in the preserved Termux build; the Vosk/Piper model runtimes are not bundled into the APK.
