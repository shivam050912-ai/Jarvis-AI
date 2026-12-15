# JARVIS Android Rebuild — Step 09 Report

Date: 2026-12-15

## Scope

Final source-level integration hardening and an explicit Android build-toolchain gate. The existing Python Brain, SQLite data model, Compose screens, music provider and app navigation were preserved.

## Changes

1. Added `scripts/verify_android_release.py` to check the pinned Android build contract, invoke the existing Python source-mirror validator, and inspect local Java, Gradle and Android SDK/build-tools readiness.
2. Added a strict `--require-toolchain` mode. CI uses this mode after installing JDK 17, Android SDK Platform 36, Build Tools 36.0.0 and Gradle 8.13, before invoking `assembleDebug`.
3. Pinned the preflight expectation to Gradle 8.13.x rather than accepting arbitrary future Gradle versions outside the project's tested configuration.
4. Reduced GitHub Actions token permissions to `contents: read`; the workflow still builds, verifies alignment/signature and uploads the debug APK.
5. Released the `SpeechRecognizer` instance after terminal error/results callbacks, instead of retaining it until the next Voice session or Activity teardown.
6. Added regression contracts for voice-recognizer teardown, the release preflight and its CI integration.
7. Added `ANDROID_RELEASE_CHECKLIST.md` with build commands, prerequisites and a real-device smoke-test sequence.

## Changed files

- `android/app/src/main/java/com/jarvis/app/MainActivity.kt`
- `.github/workflows/android-apk.yml`
- `scripts/verify_android_release.py` (new)
- `tests/test_android_release_contract.py`
- `android/README.md`
- `README.md`
- `ANDROID_RELEASE_CHECKLIST.md` (new)
- `ANDROID_REBUILD_STATUS.md`
- `ANDROID_REBUILD_STEP_09_REPORT.md` (new)

## Verification

- `python -W error::ResourceWarning -m unittest discover -s tests -q`: **813 tests passed**.
- `python -m pytest -q`: **813 passed; 91 subtests passed**.
- Android source-mirror preflight: **PASS**, 80 mirrored Python source files verified; no embedded host `.pyc` or `__pycache__` artifacts.
- Release preflight source checks: **PASS**.
- Android XML: **3 files parsed**.
- GitHub Actions YAML: **2 workflow files parsed**.
- Kotlin source: 12 files passed a syntax-diagnostic scan with no parser/syntax diagnostics. A standalone `kotlinc` compile is not a substitute for Android compilation: Android, AndroidX and Compose classpaths are unavailable here.
- The Step 08 source archive and its stored SHA-256 are checked before packaging this step.
- Step 09 ZIP integrity and SHA-256 are checked after packaging.

## Toolchain and release boundary

The release preflight in this workspace reports:

- Java 21 is present.
- Gradle 8.13.x is not installed or on PATH.
- `ANDROID_HOME` / `ANDROID_SDK_ROOT` is not configured and Android SDK Platform 36 / Build Tools 36.0.0 are not installed.
- Network name resolution from the container is unavailable, so the missing Android build toolchain could not be provisioned here.

Therefore **no Android APK was built in this workspace**. No APK alignment/signature verification, emulator install, runtime UI test, microphone permission test, Media3 playback test or physical-phone smoke test is claimed. The CI workflow has been hardened but was not run against the user's GitHub repository in this task.

Step 09 source implementation and source-level checks are complete. The installable APK and real-device smoke test remain release gates; a debug APK is not a production-signed Play Store release.

No GitHub push or remote repository mutation was performed. The separate Termux JARVIS project was not modified.

## Build compatibility references

- Android Gradle Plugin 8.13 requires Gradle 8.13: https://developer.android.com/build/releases/about-agp
- Kotlin Gradle Plugin 2.3.10 compatibility range: https://kotlinlang.org/docs/gradle-configure-project.html
- Chaquopy 17.2 Android Gradle Plugin and Python support: https://chaquo.com/chaquopy/doc/current/versions.html
- Compose BOM 2026.12.00 setup: https://developer.android.com/develop/ui/compose/setup-compose-dependencies-and-compiler
