# JARVIS Build 07.2 — Local Knowledge Refresh and Answer Delivery

Build 07.2 extends the Build 07.1 Termux package. It keeps the previous search, research, local memory and voice architecture, while adding a separated knowledge-cache updater and cleaner voice output.

## Added

- TTS-only cleanup removes citations, source lists, source URLs, local database attribution and research-status metadata. The displayed answer is not modified.
- Local fallback after an unusable online research result now checks local encyclopedia, cached research documents, and eligible verified knowledge. Private Stack Memory is only eligible for personal/explicit recall queries.
- If no useful evidence is available, JARVIS returns a clear, non-empty limitation instead of silently returning a blank response.
- Wikipedia update cache is now JARVIS-owned at `~/.local/share/jarvis/knowledge/knowledge.db` (overridable by environment variables).
- Incremental updater imports both newly created and edited main-namespace Simple English Wikipedia pages, not just new pages.
- Linked Wikidata items are cached as English labels, descriptions and aliases, with CC0 provenance metadata.
- Successful update timestamps are persisted; later runs catch up from the last successful update instead of assuming the previous job ran exactly on schedule.
- Termux JobScheduler scripts register an approximately five-day persisted task, run the first update immediately, emit `DB updated` only after successful execution, log failures, and can disable scheduling without deleting data.
- Documentation covers storage boundaries, setup, licensing and Android scheduling limitations.

## Safety and preservation

- `~/SEIA/database/seia.db` is retained as a read-only retrieval fallback and is never the updater's default destination.
- JARVIS Stack Memory and its research index remain separate from the public knowledge cache.
- Existing backups and cache records are preserved; the updater creates a SQLite backup before changing content.
- No database, voice model, credential or private personal data is bundled in this ZIP.
- Build 06 remains a separate locked baseline and is not modified.

## Known limits

- The cache is incremental, not a full offline mirror of Wikipedia or Wikidata. Wikidata coverage is limited to records linked from recently changed Wikipedia pages and small batches of stale cached entities.
- Android JobScheduler periods are approximate and may be delayed by battery, network and vendor policies. A phone that is powered off cannot run the scheduled job.
- The initial catch-up window is 20 days. If the last successful update is more than 29 days old, the updater aborts safely rather than silently skipping a gap outside the documented RecentChanges retention window.
- A live first sync and real Android notification/audio test must be performed on the user's phone; this build environment cannot execute Termux's Android APIs.
