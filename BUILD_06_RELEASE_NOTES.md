# JARVIS Search Engine Build 06 — Test Isolation & Resource Cleanup

## Root cause of the repeated Termux test failures

The two recurring `IntegrationRepairTests` failures were caused by tests silently reading the developer's real `~/SEIA/database/seia.db`. When that database contained a matching `Quantum computing` article, JARVIS correctly answered locally and skipped automatic web research. The tests incorrectly assumed a local encyclopedia miss and therefore asserted that the mocked web research engine had been called. The same hidden dependency affected tests that expected research lifecycle state to change.

Build 06 fixes the test fixtures, not the production local-first behavior:
- `tests/test_integration_repairs.py` constructs test brains with local Wikipedia disabled and adds a regression test confirming the fixture is isolated.
- `tests/test_brain.py` uses mocked Wikipedia responses without attaching to the user's local encyclopedia.
- `tests/test_ingestion.py` points test brains to a missing, test-local Wikipedia database so real local articles cannot mask the RAG ingestion assertions.
- Production JARVIS still uses `~/SEIA/database/seia.db` by default, unless the user explicitly disables or redirects it.

## SQLite resource cleanup

The updater used `with sqlite3.connect(...)`, which commits or rolls back but does not close the SQLite connection. Build 06 uses `contextlib.closing` for the updater's main connection and closes test connections explicitly. This removes ResourceWarnings at test shutdown and releases the file handle promptly on Android.

## Validation performed

- `python -m compileall -q .`: PASS.
- `python -W error::ResourceWarning -m unittest discover -s tests -q`: 705 tests PASS.
- `python -m pytest -q`: 705 passed, 88 subtests passed.
- Repeated both test runners with a simulated `~/SEIA/database/seia.db` containing a `Quantum computing` article: PASS. No `JARVIS_DISABLE_WIKIPEDIA` environment override was needed.
- Re-ran the package-level test suite after ZIP creation: PASS.
- ZIP integrity and source checksums: PASS.
- Source package contains no SQLite database, WAL/SHM, credentials, bytecode, or test cache files.

These are local automated tests. They do not prove every live web provider, live Wikimedia rate-limit state, or every user-specific Android/Termux setup is bug-free. Live-provider accuracy still requires real-device review.
