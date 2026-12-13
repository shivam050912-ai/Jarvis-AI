# JARVIS Android 0.2.3 (Android 7+, arm64-v8a / x86_64)

## Build from Termux
1. Create an empty GitHub repo named JARVIS.
2. In this folder:

       pkg install git gh
       gh auth login
       git init -b main && git add . && git commit -m "Android app"
       git remote add origin https://github.com/OWNER/JARVIS.git
       gh auth setup-git && git push -u origin main

3. GitHub > Actions > apk > download JARVIS-apk, unzip, install.

## Permanent signing key (do this before storing real data)

       pkg install openjdk-17
       keytool -genkeypair -keystore ~/jarvis.jks -alias jarvis -keyalg RSA -keysize 2048 -validity 10000
       gh secret set KEYSTORE_PASSWORD
       base64 -w0 ~/jarvis.jks | gh secret set KEYSTORE_B64

Keep jarvis.jks safe and never commit it. Release: `git tag v0.2.3 && git push origin v0.2.3`

## Bring Termux memory
Copy database/seia_stack.db to Downloads, then Settings > Import database.

## Privacy and backup
Android cloud backup and device transfer are disabled: database, chat history, internal backups and app files are all excluded. Uninstalling deletes them. Use Settings > Export to keep a copy (unencrypted), by USB or any way you choose. Some phone makers have their own clone tools; check those separately.

## Features
- Commands: `help`, `teach`, `learn`, `explain`, `research`, `decide`.
- The workflow uploads the APK first, then tests it on an Android emulator. Read the test step: research results are in the `JARVIS_TEST` log lines.
- A `v*` tag releases only a signed APK, and only after tests pass.
- Devices: arm64-v8a and x86_64, Android 7+. 32-bit phones are not supported (Python 3.14 has no 32-bit build in Chaquopy).
- Voice is not implemented. A future speech layer should send its text to `bridge.send`.
- Manual checks on your phone: install, keyboard, research on mobile data and Wi-Fi, airplane mode, export/import, reopen during `learn`.
