# JARVIS Android Rebuild — Step 10 Report

Date: 2026-12-15
App development version: **7.0.5-dev** (`versionCode = 705`)

## Scope

Voice-recognition session lifecycle hardening, cancellation safety, regression coverage, and clean source packaging. The existing Python Brain, mirrored Python modules, SQLite schema, Compose navigation, Dark Aurora UI, settings, research, report export and Media3 integration were preserved.

## Confirmed issue and correction

Android SpeechRecognizer can call `onEndOfSpeech` before delivering the terminal `onResults` or `onError` callback. The prior implementation set `isListening = false` immediately and used that same value as the sole duplicate-session guard. A user tapping Voice during the final-result interval could therefore begin a new recognizer and destroy the recognizer that was still processing the previous utterance.

Step 10 separates the UI's active-listening state from the recognizer session lock:

1. `isVoiceSessionActive` remains true from recognizer creation until a terminal callback or explicit cancellation.
2. A Voice tap while that session is still active cancels and releases it rather than creating another recognizer.
3. `beginVoiceRecognition` refuses to create a second recognizer while a session is active.
4. `onResults`, `onError` and `onEndOfSpeech` verify that their recognizer is still the current instance before mutating UI or app state.
5. `releaseSpeechRecognizer` is identity-guarded and idempotent; it resets session/listening state, optionally cancels, and destroys the recognizer once.
6. Activity teardown uses the same cancellation/release path.
7. The Compose voice-active signal and saved interrupted-voice state account for the final-result interval, so the control remains represented as active until the session actually ends.

The Step 9 source was also checked directly: the microphone permission launcher has exactly one call site, protected by its pending-request guard. No duplicate-launch defect was found in that recovered source snapshot.

## App build identity

- `versionCode`: 705
- `versionName`: `7.0.5-dev`
- GitHub Actions artifact label updated to `JARVIS-7.0.5-dev-Android-debug-APK`.

This is the Android app's development version only. The preserved Python JARVIS core remains the 7.0.3 baseline.

## Changed files

- `android/app/src/main/java/com/jarvis/app/MainActivity.kt`
- `android/app/build.gradle.kts`
- `.github/workflows/android-apk.yml`
- `tests/test_android_release_contract.py`
- `android/README.md`
- `README.md`
- `ANDROID_RELEASE_CHECKLIST.md`
- `PACKAGE_MANIFEST.txt`
- `ANDROID_REBUILD_STATUS.md`
- `ANDROID_REBUILD_STEP_10_REPORT.md` (this report)

## Verification

- `python -W error::ResourceWarning -m unittest discover -s tests -q`: **817 tests passed**.
- `python -m pytest -q`: **817 passed; 91 subtests passed**.
- Android source-mirror validation: **PASS**, all 80 mirrored Python files match and embedded package contains no host cache/bytecode.
- Kotlin syntax diagnostic scan: **12 files, no syntax-pattern diagnostics** using the locally available Kotlin 1.9 compiler front end. The compiler command still exits nonzero because Android, AndroidX, Compose and Chaquopy classpaths are absent; this is not a semantic Android/Kotlin build.
- Android release source preflight: **SOURCE PASS**.
- Android XML validation: **3 files parsed successfully**.
- GitHub Actions YAML validation: **2 workflow files parsed successfully**.
- Added four Step 10 release-contract tests for session locking, identity-guarded teardown, the single permission launcher call site and app version consistency.

## Build and device verification boundary

The workspace has Java 21, but does not have Gradle 8.13.x, an Android SDK directory, Android SDK Platform 36 or Android Build Tools 36.0.0. The strict toolchain preflight therefore cannot pass. **No APK was assembled in this workspace.** No zipalign/apksigner check, emulator install, runtime rendering, microphone permission test, real SpeechRecognizer test, Media3 playback test or physical-device smoke test is claimed.

The GitHub Actions workflow was edited and YAML/source-contract validated, but was not executed against the user's GitHub repository. A successful CI APK build and the manual device smoke test in `ANDROID_RELEASE_CHECKLIST.md` remain release gates.

No GitHub push or remote repository mutation was performed. The separate Termux `~/JARVIS` project was not modified.
