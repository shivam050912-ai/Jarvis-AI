# Upload JARVIS to GitHub and build the Android APK

This package contains the complete repository source plus a GitHub Actions workflow. **Extract the ZIP first. Do not upload the ZIP as a single file**: GitHub must receive the files and the `.github/workflows/` folder so it can run the APK workflow.

## 1. Create the repository

Create an empty repository in your GitHub account. Keep it **Private** for personal use unless you intentionally choose otherwise. Do not add a README, license or `.gitignore` during repository creation because those files are already in this package.

## 2. Push the extracted source

Open Termux in the extracted `JARVIS/` folder and run the following. Replace the repository URL with your own private repository URL.

```bash
pkg install git -y
cd /path/to/extracted/JARVIS || exit
git init
git config user.name "Shivam Kumar"
git config user.email "YOUR_GITHUB_COMMIT_EMAIL"
git add .
git status --short
git commit -m "JARVIS 7.0.3 Android APK build"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/YOUR_REPOSITORY.git
git push -u origin main
```

Review `git status --short` before committing. Sign in through GitHub's supported credential flow when Git prompts; never paste a personal access token into source files, the remote URL, chat or a committed command history file.

## 3. Download the APK

1. Open the repository on GitHub and select **Actions**.
2. Open the latest **Build JARVIS Android APK** run.
3. Wait for the workflow to show a green successful status.
4. Under **Artifacts**, download `JARVIS-7.0.3-Android-debug-APK`.
5. Extract the artifact. It contains `app-debug.apk` and `app-debug.apk.sha256`.
6. Install `app-debug.apk` on the Android phone. Android may ask you to allow installation from the app used to open the APK.

The workflow runs after each push and pull request, and it can also be started from **Actions → Build JARVIS Android APK → Run workflow**. The APK is a debug-signed personal-installation build, not a Play Store production release.

## 4. Optional Jamendo downloads

Audius playback works without an API key. Jamendo search and provider-authorized downloads require the project owner's own Jamendo developer client ID. Store it as a repository Actions secret named `JARVIS_JAMENDO_CLIENT_ID` only if the Gradle workflow is configured to pass that secret to the build; do not put the value in this repository. Without it, JARVIS continues to work with Audius and download requests are correctly refused for stream-only tracks.

## 5. Repository safety

- Keep the repository private for private personal use.
- Do not commit personal SQLite databases, `.env` files, API keys, Vosk/Piper model weights, generated audio or Android signing keys.
- Build 06 remains a separately locked baseline and is not modified by this package.
- A signed production release requires a signing key stored as GitHub secrets. Never commit a keystore or signing password.
