# JARVIS Android Rebuild — Step 08 Report

Date: 2026-12-15

## Scope

Android 16 / API 36 compatibility and reproducible APK source preflight. The JARVIS Brain, SQLite schema, voice engines, music provider and existing app workflows were not replaced.

## Changes

1. **Raised target API to 36.** `android/app/build.gradle.kts` now uses `compileSdk = 36` and `targetSdk = 36`. This aligns the app with the Google Play target API requirement that took effect on 2026-08-31 for new apps and updates.
2. **Configured edge-to-edge system bars.** `MainActivity.kt` opts into edge-to-edge with `WindowCompat`, transparent status/navigation bars and light system-bar icons for the dark UI.
3. **Protected app content from system bars.** `JarvisAppShell.kt` applies `WindowInsets.safeDrawing` to the top-level UI so chat, bottom navigation and content are not obscured by status bars, navigation controls or display cutouts.
4. **Removed host-generated Python bytecode from the Chaquopy source set.** Removed 11 `__pycache__` directories and 79 `.pyc` files under `android/app/src/main/python`; the Android package now contains source files only.
5. **Added a source-preflight validator.** `scripts/verify_android_source.py` checks root/embedded Python mirror parity, Android-specific music backend presence, absence of cached bytecode, Python runtime version 3.12, and SDK/ABI requirements.
6. **Strengthened GitHub Actions APK gating.** `.github/workflows/android-apk.yml` now sets up Python 3.12, runs the source preflight, unittest suite and pytest suite before installing/building the Android toolchain.
7. **Updated documentation and release contracts.** Added tests for target API 36, edge-to-edge insets, clean Chaquopy packaging and the CI source-validation gate.

## Changed files

- `android/app/build.gradle.kts`
- `android/app/src/main/java/com/jarvis/app/MainActivity.kt`
- `android/app/src/main/java/com/jarvis/app/ui/JarvisAppShell.kt`
- `.github/workflows/android-apk.yml`
- `scripts/verify_android_source.py` (new)
- `tests/test_android_release_contract.py`
- `android/README.md`
- `README.md`
- `PACKAGE_MANIFEST.txt`
- `ANDROID_REBUILD_STATUS.md`

## Verification

- Android source preflight: **PASS** — 80 mirrored Python files; all contents matched; no Android-source `__pycache__` or `.pyc` files.
- unittest: **810 tests passed**.
- pytest: **810 tests passed; 91 subtests passed**.
- Kotlin structural delimiter scan: **12 Kotlin files passed**. This is not Kotlin/Android semantic compilation.
- Android XML parse: **3 files passed**.
- GitHub Actions YAML parse: **2 workflow files passed**.
- Steps 01–07 ZIP checksums and archive integrity: **all passed**.
- Android Gradle versions cross-checked against current vendor compatibility documentation: AGP 8.13.x with Gradle 8.13; Kotlin Gradle Plugin 2.3.10 compatibility range; Chaquopy 17.2.0 support for Python 3.12, minSdk 24 and AGP 8.x.

## Release limitation

No Android APK was built in this workspace. `gradle`, `sdkmanager` and `adb` are unavailable here; Java is present, but an Android SDK and Gradle installation are not. Therefore no APK compilation, zipalign, APK signing verification, installation, emulator rendering or physical-device smoke test is claimed. The GitHub Actions workflow is configured to run those APK build/alignment/signature checks after source validation, but this workflow has not been executed from this workspace.

This remains a source package with an automated CI build path, not a build-verified APK or a production-signed Play Store release. No GitHub push was made and the separate Termux JARVIS project was not modified.

## External compatibility references

- Google Play target API requirements: https://developer.android.com/google/play/requirements/target-sdk
- Android 16 behavior changes for apps targeting API 36: https://developer.android.com/about/versions/16/behavior-changes-16
- Android Gradle Plugin / Gradle compatibility: https://developer.android.com/build/releases/about-agp
- Kotlin Gradle Plugin compatibility: https://kotlinlang.org/docs/gradle-configure-project.html
- Chaquopy Gradle and Python compatibility: https://chaquo.com/chaquopy/doc/current/android.html and https://chaquo.com/chaquopy/doc/current/versions.html
