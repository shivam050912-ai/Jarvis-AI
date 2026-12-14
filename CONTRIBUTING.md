# Contributing

1. Create a branch for one focused change.
2. Keep personal data, credentials, local SQLite databases, voice models and recordings out of commits.
3. Add or update tests for behavior changes.
4. Run `bash scripts/run_tests.sh` before opening a pull request.
5. Describe device-specific validation separately from automated test results.

Voice changes should preserve the optional nature of voice mode: normal text mode must continue to work when microphone, Vosk, Piper or model assets are absent.
