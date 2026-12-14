# Build the JARVIS APK on GitHub

This archive is the complete repository source tree. **Extract the ZIP first** and place the contents of the `JARVIS/` folder at the root of a new GitHub repository. Do not upload only the ZIP file: GitHub Actions needs `.github/workflows/android-apk.yml` and the `android/` folder to exist as repository files.

## Upload

1. Create an empty repository on GitHub.
2. Extract `JARVIS_7_0_3_GITHUB_APK_READY.zip` on your phone or computer.
3. Upload the contents inside the extracted `JARVIS/` folder to the repository root, keeping folder structure intact (especially `.github/workflows/` and `android/`).
4. Commit the upload to the `main` branch.

The **Build JARVIS Android APK** workflow starts automatically on a push to `main`. It installs JDK 17, Gradle 8.13 and Android SDK 36, then builds `android/app/build/outputs/apk/debug/app-debug.apk`.

## Download the APK

Open the repository on GitHub, select **Actions**, open the latest successful **Build JARVIS Android APK** run, and download the `JARVIS-7.0.3-debug-apk` artifact. Extract the downloaded artifact ZIP to get `app-debug.apk`, then install it on Android. You may need to allow installation from your browser or file manager.

For a tagged release, create and push a tag such as `v7.0.3`. The same workflow builds the APK and attaches it to the GitHub Release. The APK is a debug-signed build intended for personal testing and installation; a production signing key and Play Store release are not configured.

## Repository safety

Review repository visibility before uploading. `.gitignore` excludes databases, user data, secrets, downloaded voice models, generated audio, Python caches and Android build outputs. Do not upload the legacy `~/SEIA` database, personal JARVIS databases, model weights, or any credentials.

This package operation does not access or modify your phone's live project directories and does not push anything to GitHub for you.
