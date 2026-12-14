# JARVIS Search Engine Build 04

## Research answer fallback
- Explicit `:online` now controls the first attempt only. If online research returns no usable answer, JARVIS silently queries its local Simple English Wikipedia FTS5 database before abstaining.
- Local fallback uses the original topic, analyzed topic, and conservative generic entity-type variants (for example, a trailing `movie` or `film` qualifier). It does not contain pre-written answers for individual subjects.
- A relevant answer extracted from one successful provider is retained rather than rejected solely because a second provider did not corroborate it.
- When exactly one provider supplies the usable answer, JARVIS displays that provider answer provisionally, then silently compares it with the corresponding local encyclopedia answer. An equivalent answer is marked as locally cross-checked internally; a mismatch never contaminates or replaces the provider-only answer. The final answer is not printed twice.
- The comparison is deterministic lexical equivalence, not a semantic entailment model. It is deliberately conservative.

## Result opening
- Both `open 1` and `open:1` open the first result from the latest search page. The latter was missing in Build 03 and previously fell through to web search.

## Simple English Wikipedia database update
- Added `python -m tools.update_simple_wikipedia --days 20`.
- The updater enumerates newly created main-namespace pages from Simple English Wikipedia's MediaWiki RecentChanges API, retrieves full plain-text page extracts in API-sized batches, and incrementally inserts articles into the existing `wiki(title, body)` FTS5 table.
- Existing article rows are never overwritten or duplicated.
- A SQLite online backup is created before any database write. The update is one transaction; a failed insertion rolls back.
- The updater refuses missing or unexpected database schemas, supports `--dry-run`, and does not touch JARVIS Stack Memory or the JARVIS research document index.
- Default target: `~/SEIA/database/seia.db`, the local Simple English Wikipedia database configured in `memory/wikipedia_memory.py`.

## Validation
- `python -m compileall -q .`: PASS.
- `python -m unittest discover -s tests -q`: 701 tests PASS.
- `python -m pytest -q`: 701 passed, 88 subtests passed.
- Tests use deterministic mocks and temporary SQLite databases. They do not prove live provider availability, live API rate limits, or answer accuracy on the user's current network.
