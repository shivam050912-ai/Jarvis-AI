# JARVIS Android — Dark Aurora (7.0.5-dev)

This Android app wraps the existing JARVIS Python Brain in a native Jetpack Compose interface and targets Android 16 (API 36) for current platform and Google Play submission requirements. The project keeps the original local-first intelligence, SQLite memory, search/research pipeline, speech hooks and Android Media3 player rather than replacing them with a hosted AI API.

## Current app surfaces

- **Chat:** existing Python Brain, voice input, text-to-speech, music commands and research-report export.
- **History:** locally persisted recent chat transcript, search and safe clear with confirmation.
- **Library:** live Stack Memory, knowledge and ingested research items from the existing SQLite database.
- **Research:** runs the existing `research <query>` pipeline and keeps the latest completed report in app-private storage for later export.
- **Settings:** persistent automatic voice replies and automatic online research controls.
- **Dark Aurora UI:** reusable Compose components, animated JARVIS core, thinking indicator and message entrance transitions; edge-to-edge is explicitly configured with safe-drawing insets.

## Privacy and permission behavior

- Microphone permission is requested only when the user taps the Voice control. Denying it does not disable text chat.
- Voice recognition remains in an active session through the final-result callback after the user stops speaking. A second tap cancels that pending result instead of starting a competing recognizer; late callbacks from cancelled sessions are ignored.
- Notification permission is not requested at launch. Background knowledge refresh can still run if notifications are denied; the success notification may be suppressed by Android.
- No broad external-storage permission is declared. Report export uses Android's document picker. Music downloads use the shared Music directory on Android 10+ and app-specific external storage on older Android releases.
- Conversation history, settings and the last completed research report are stored locally in app-private storage.
- Online access is used for fresh research and connected media/search providers. No hosted AI model or paid AI API is introduced.

## Build requirements

- JDK 17
- Gradle 8.13
- Android SDK Platform 36 and Build Tools 36.0.0
- Network access to Google Maven, Maven Central, Chaquopy repositories and Python package repositories

From this directory, using an installed Gradle 8.13 distribution:

```bash
gradle --no-daemon --stacktrace assembleDebug
```

The debug APK is written to:

`app/build/outputs/apk/debug/app-debug.apk`

Optional Jamendo provider configuration is supplied through the Gradle project property `JARVIS_JAMENDO_CLIENT_ID` (the CI workflow reads the `JARVIS_JAMENDO_CLIENT_ID` repository secret). The app can build with an empty value; provider-dependent functions may be unavailable.

## Verification and release status

Before the APK build, GitHub Actions validates the embedded Python source mirror, rejects cached host bytecode in the Chaquopy source set, runs the complete Python regression suite, and verifies that JDK, Gradle and Android SDK/build-tools are installed. You can run the same source/toolchain preflight locally with:

```bash
python scripts/verify_android_release.py
```

To require a complete local Android toolchain, use `python scripts/verify_android_release.py --require-toolchain`. The source package's Python regression suite is run with:

```bash
python -W error::ResourceWarning -m unittest discover -s tests -q
python -m pytest -q
```

The GitHub Actions workflow at `.github/workflows/android-apk.yml` builds a debug APK, verifies zip alignment and APK signature, and uploads the artifact. It has not been run from this workspace.

**Important:** this source snapshot has not yet passed a real Android Gradle build, install, emulator test or physical-phone smoke test. Kotlin parser checks and Python tests do not prove that an APK compiles or that UI, voice, notifications and Media3 playback work on a device. A successful CI build and a device smoke test are still release gates. This package is not a Play Store production-signed release.
