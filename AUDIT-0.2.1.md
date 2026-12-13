# Audit 0.2.1
Reviewed: Android manifest, activity, bridge, Gradle, workflow, version references, paths, backup, import/export, learning flow. The Brain modules are covered by the existing tests; they were not line-by-line re-reviewed for logic bugs.

| Check | Result |
|---|---|
| Python tests (desktop, Python 3.12) | 472 passed |
| Java compile against API 23 android.jar + Chaquopy stubs | Passed |
| Gradle build / APK | Not run (Google and Maven repositories unreachable) |
| Emulator test, live research, phone install | Not run |

## Needs GitHub Actions
Real build on Python 3.14, packaging, emulator test, signed release.

## Check on your phone
Install, keyboard, rotation, export then import, reopen during `learn`, research on Wi-Fi and mobile data, airplane mode.

## Known limits
No voice. No 32-bit phones. Android may kill a long research if the app is in the background. Exports are unencrypted. Only the last 200 messages are shown. Import rejects databases whose structure differs from this version.
