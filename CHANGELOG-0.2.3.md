# JARVIS Android 0.2.3

- Fixed database schema validation to preserve declared column order.
- Added a regression test rejecting reordered `app_state` columns during import.
- Retained v0.2.2 database validation, import rollback, learning recovery, privacy and UI changes.
- Android APK build and emulator/device validation still require GitHub Actions and a real Android device.
