# JARVIS 7.0.3 Android App

The Android app embeds the JARVIS Python Brain with Chaquopy and plays supported online audio inside the app using AndroidX Media3 (ExoPlayer + MediaSession). Users do not need MPV, VLC, Termux:API or a separate music player for online streaming.

## Automated GitHub APK build

The repository includes `.github/workflows/android-apk.yml`. Push the extracted repository contents to the `main` branch or run **Build JARVIS Android APK** manually from GitHub Actions. The workflow provisions JDK 17, Gradle 8.13 and Android SDK Platform 36 / Build Tools 36.0.0, then runs:

```bash
gradle --no-daemon :app:assembleDebug
```

The resulting APK is uploaded as the `JARVIS-7.0.3-debug-apk` workflow artifact. A `v*` tag also attaches the APK to a GitHub Release. The local build output is `app/build/outputs/apk/debug/app-debug.apk`.

## Local build requirements

- JDK 17
- Gradle 8.13
- Android SDK Platform 36 and Build Tools 36.0.0
- Internet access to Google Maven, Maven Central, Chaquopy's Maven/Python package repositories and online providers

## App capabilities

- Local Python Brain, SQLite Stack Memory, online research and source-aware answers.
- Text input and send, device speech recognition with an offline preference, and Android TextToSpeech in `en-IN`.
- Research report export using Android's document picker.
- Audius online search/streaming by default; optional Jamendo support with an owner-provided developer client ID.
- Multiple song results are shown as numbered choices. Enter the selected number to start playback.
- Playback controls: previous, pause, resume, next and stop. `:loop` toggles repeat-current-track; turning it off restores queue repeat.
- Background playback and system media controls through MediaSession.
- A network-constrained five-day knowledge refresh job.

## Music catalogue and downloads

Audius is the default read-only search/stream provider. Jamendo is optional and requires the app owner's developer client ID. These catalogues do not guarantee every commercial or Bollywood release. JARVIS streams HTTPS URLs and does not save remote tracks in this Android build. Track availability, provider rate limits and territorial restrictions are controlled by each provider.

To include Jamendo in a local build, add `JARVIS_JAMENDO_CLIENT_ID=your-client-id` to your user-level `~/.gradle/gradle.properties`; never commit the ID. GitHub Actions builds work without the optional Jamendo ID and use Audius by default.

## Voice and data

Android voice input uses the device's installed SpeechRecognizer with an offline preference; actual offline operation depends on the device's recognition service. Answers are spoken using Android TextToSpeech. Termux Vosk/Piper models remain outside the APK.

Python databases, knowledge cache and report working files are stored under app-private storage. Export Research TXT copies the latest report through Android's document picker. The legacy `~/SEIA` database is not imported or modified.

## Signing and device checks

The automated build produces an installable debug-signed APK for personal use. A production signing key is deliberately not embedded in the repository; configure protected GitHub secrets and a separate release-signing step before public/production distribution.

The authoring environment cannot emulate a physical Android device. After the first GitHub build, install the APK and test first launch, permissions, text questions, voice input/output, real music streaming, media notification controls, report export and scheduled background refresh on the target phone.
