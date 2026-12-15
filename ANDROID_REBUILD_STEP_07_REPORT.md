# JARVIS Android Rebuild — Step 07 Report

Date: 2026-12-15  
Status: Implemented and source-level verified.

## Scope

Step 07 makes Android permissions contextual and avoids asking for broad device access before the user invokes a feature.

- Removed the combined permission request from app startup. Opening JARVIS no longer immediately asks for microphone, notification or legacy storage permission.
- Microphone permission is requested only after the user taps Voice. The Android Activity Result API handles the result; granting permission starts speech recognition immediately.
- A denied microphone request leaves text chat available. When Android no longer offers another permission prompt, JARVIS explains how to enable microphone access from Android App Settings.
- Kept `POST_NOTIFICATIONS` declared for optional background knowledge-update notifications, but no longer requests it on launch. A denied notification permission does not block the scheduled database update.
- Removed the broad `WRITE_EXTERNAL_STORAGE` permission. Report export continues to use Android's system document picker.
- Music downloads use the shared Music/JARVIS Downloads directory on Android 10+ where scoped storage applies. On older Android versions they use the app-specific external Music directory, avoiding a legacy storage permission prompt.
- Added release-contract coverage for the contextual microphone permission flow and both storage destinations.

## Files changed

- `android/app/src/main/java/com/jarvis/app/MainActivity.kt`
- `android/app/src/main/java/com/jarvis/app/music/NativeMusicPlayer.kt`
- `android/app/src/main/AndroidManifest.xml`
- `tests/test_android_release_contract.py`
- `android/README.md`
- `PACKAGE_MANIFEST.txt`
- `ANDROID_REBUILD_STATUS.md`
- `ANDROID_REBUILD_STEP_07_REPORT.md`

No Python Brain, query understanding, reasoning, retrieval, online research, Stack Memory, SQLite schema, voice model or search connector source was replaced.

## Verification

- Full unittest suite: **808 tests passed**.
- Full pytest suite: **808 passed, 91 subtests passed**.
- Python compile check: passed for Android bridge, embedded Android Python and test sources.
- Android XML: **3 files parsed successfully**.
- Kotlin parser scan across **12 source files**: no syntax/parser diagnostics. The Kotlin compiler cannot complete semantic compilation because Android, Compose and Chaquopy dependency classpaths are unavailable in this workspace.
- Steps 01–06 ZIP archives: SHA-256 checksums matched and ZIP integrity checks passed.
- New release-contract test confirms startup does not request runtime permissions, the microphone permission is requested only from Voice, denied permission retains a typed-chat fallback, broad storage permission is absent, and both Android download storage paths are configured.

## Not verified

This is a source-level implementation, not a verified APK. No Gradle executable, Gradle wrapper or Android SDK is available in this workspace. Android Gradle compilation, resource linking, APK signing/alignment, installation, emulator/device UI tests, actual permission dialogs, SpeechRecognizer, TTS, notifications and Media3 playback remain to be tested in Android CI or on a physical device.

No GitHub push or repository mutation was performed. The separate Termux `~/JARVIS` project was not modified.
