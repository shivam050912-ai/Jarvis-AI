# JARVIS Search Engine Build 05

## Wikipedia updater rate-limit repair

Build 04's first live dry-run reached the Simple English Wikipedia RecentChanges API, but the subsequent extract request received HTTP 429. Build 04 retried only three times with short fixed delays and did not honor the server's `Retry-After` response.

Build 05 changes:
- Honors numeric and HTTP-date `Retry-After` headers for HTTP 429/503.
- Uses conservative exponential backoff when the server does not provide `Retry-After`.
- Allows up to seven attempts and caps an individual wait at 120 seconds.
- Spaces all requests on the same session by at least one second, including the RecentChanges-to-extract transition.
- Reduces extract batches from 20 titles to 5.
- Uses a descriptive MediaWiki API etiquette User-Agent.
- Reports a concise safe-abort message when retries are exhausted.
- Completes all API fetching before creating a backup or modifying SQLite; a rate-limit failure therefore leaves the database unchanged.

## Verification
- `python -m compileall -q .`: PASS.
- `python -m unittest discover -s tests -q`: 704 tests PASS.
- `python -m pytest -q`: 704 passed, 88 subtests passed.
- Added tests for Retry-After handling, repeated 429 safe abort, and five-title request batching.

These are offline tests using mocked MediaWiki responses. They do not guarantee that Wikimedia will immediately lift a live IP/network rate limit. If a 429 persists after the supported backoff, wait and retry later.
