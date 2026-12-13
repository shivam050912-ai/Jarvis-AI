# Audit 0.2.3

## Scope
Targeted correction of the v0.2.2 SQLite schema-signature issue, plus the existing automated test suite.

## Fix
`android/app/src/main/python/bridge.py`: `_signature()` now preserves the order of table-definition parts instead of sorting them. This matters because some application SQL uses positional `INSERT ... VALUES (...)` statements. A reordered `app_state` table is now rejected during import.

## Regression coverage
Added `test_column_order_changes_are_rejected` to `tests/test_android_bridge.py`. It verifies both signature inequality and rejection of an imported database whose `app_state` columns are reordered.

## Test result
478 tests passed under Python 3.13.5 in the available isolated environment.

## Not verified
No Android SDK/Gradle build, emulator, live research, or physical-device installation was run in this environment. These must be verified through GitHub Actions and on the target phone.

## Privacy
The ZIP contains source and build configuration only. Do not commit a signing key, passwords, personal database, or exported user data.
