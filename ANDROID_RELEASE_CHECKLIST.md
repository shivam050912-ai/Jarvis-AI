# JARVIS Android — Release Checklist

This checklist distinguishes source validation from an installable APK and a device-verified release.

## Automated checks

Run from the repository root:

```bash
python scripts/verify_android_source.py
python scripts/verify_android_release.py
python -W error::ResourceWarning -m unittest discover -s tests -q
python -m pytest -q
```

The release preflight checks the pinned Android build contract and reports whether Java, Gradle and Android SDK components are installed. To make the toolchain check blocking (as in CI), run:

```bash
python scripts/verify_android_release.py --require-toolchain
```

## Android build requirements

- JDK 17 or newer.
- Gradle 8.13.x (the version pinned by the Android Gradle Plugin 8.13 build).
- Android SDK Platform 36.
- Android Build Tools 36.0.0 (including `zipalign` and `apksigner`).
- Android platform-tools (`adb`).
- Network access to Google Maven, Maven Central, Chaquopy and Python package repositories.

The CI workflow provisions those tools, validates both Python regression suites and the source mirror, builds `assembleDebug`, checks alignment and APK signature, and uploads the debug APK with its SHA-256 checksum.

## Manual device smoke test — required before calling the app device-verified

1. Install the CI-produced debug APK on an Android 7.0+ device (API 24+).
2. Launch JARVIS and confirm the local Brain initializes without a crash.
3. Send a normal text question; verify that exactly one answer appears.
4. Open History, search a prior question, use it in Chat, then clear history and confirm Library data remains.
5. Open Library and refresh; verify local memory/knowledge/document records appear when present.
6. Run a research query; wait for completion, close/reopen the app, then confirm the last report is restored and exports as a `.txt` file.
7. Toggle Auto Speak and Auto Research, restart the app and verify both settings persist.
8. Tap Voice and verify microphone permission is requested only at that moment; test both grant and deny paths.
9. Speak a short phrase, then tap Voice while the status says “Processing voice...”; confirm the pending session cancels cleanly, does not start a second recognizer, and a later retry works normally.
10. Play/pause/skip/loop a music track; verify notification controls and background playback.
11. Rotate/recreate the Activity and verify the selected tab, unsent draft and saved report remain available.

A green Python test suite or a successful APK assembly does not replace this device smoke test. A debug APK is not a Play Store production-signed release.
