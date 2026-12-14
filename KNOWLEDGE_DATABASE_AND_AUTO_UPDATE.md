# JARVIS local knowledge database and automatic refresh

## Storage separation

JARVIS's automatically maintained public-knowledge cache is stored at:

`~/.local/share/jarvis/knowledge/knowledge.db`

This is separate from:

- `database/seia_stack.db` — Stack Memory and JARVIS's curated knowledge.
- The research-document database and its separate FTS search index.
- `~/SEIA/database/seia.db` — the pre-existing legacy Simple English Wikipedia database.

The legacy `~/SEIA/database/seia.db` remains a read-only fallback for local retrieval. The new updater never writes to it, moves it, renames it, or copies over it. Recent and edited pages are stored in the JARVIS-owned cache and take priority over duplicate older pages during retrieval.

## Included sources

1. **Simple English Wikipedia** — new and edited main-namespace pages are discovered through MediaWiki RecentChanges and stored as plain-text FTS5 records.
2. **Wikidata** — linked QIDs are fetched from the Wikidata API and cached as English labels, descriptions, and aliases. Wikidata structured data is CC0; the cache records that license and its source URL.
3. **Crossref** — scholarly works are discovered through its public REST API. JARVIS caches bibliographic facts (title, authors, journal, year, publisher, DOI and work type), and refreshes previously cached records during five-day updates. Abstracts are deliberately excluded because they may remain copyrighted. Crossref says most bibliographic metadata is reusable and its generated data is CC0.
4. **Previously researched documents** — JARVIS's existing multi-provider research and document-ingestion pipeline continues storing pages from the websites it retrieves. These records are searched through the local research index; they are not silently treated as verified knowledge.

This is an incremental, phone-sized cache, not a complete mirror of Wikipedia, Wikidata or Crossref. It does not download millions of records or a full encyclopedia dump. Crossref metadata is discovered during research and cached locally; the five-day updater refreshes cached DOI records in small batches. The existing legacy encyclopedia remains available read-only while the new cache accumulates current content.

## Manual update

From the JARVIS folder:

```bash
python -m tools.update_simple_wikipedia
```

The first run checks the last 20 days to catch up with the 10–20-day-old legacy index you reported. Successful runs store a timestamp cursor. Later runs process changes since the last successful update, so the five-day Android job does not simply skip the interval. New pages are inserted; edited pages replace their older cache entry. Linked Wikidata records are added and stale cached entities are refreshed in small batches. A timestamped SQLite backup is made before content changes.

To inspect available changes without writing:

```bash
python -m tools.update_simple_wikipedia --dry-run
```

The update is prepared before the write transaction. A failed API request does not advance the successful-update cursor; pages that the API successfully reports as deleted, unavailable or too short are counted as skipped and do not hold the cursor back indefinitely. If the last successful update is more than 29 days old, the updater stops safely rather than claiming the RecentChanges API can cover a longer gap.

## Automatic five-day refresh on Android

One-time phone setup:

1. Install the **Termux:API companion app from the same distribution source as Termux**.
2. In Termux, run:

```bash
pkg install -y termux-api
bash scripts/setup_knowledge_updates_termux.sh
```

The setup registers a persisted Android JobScheduler task with a five-day period and a network requirement. After registering, it performs the first update immediately. On successful updates, Android shows a small `JARVIS — DB updated` notification when the notification API is available. Failed updates are logged and do not show a success notification.

Android JobScheduler is approximate: battery saver, Doze, missing network, app force-stop behaviour, and Android vendor restrictions can delay jobs. It is not a guarantee that the database changes at an exact five-day wall-clock time. The scheduled task survives normal reboots when Android honours persisted jobs; it cannot run while the device is powered off.

Logs are written to `logs/knowledge_update.log`.

To disable the scheduled job:

```bash
bash scripts/disable_knowledge_updates_termux.sh
```

Disabling the job does not delete the local database or any existing backups.

## Licensing and source attribution

Wikipedia text is reused under its applicable Creative Commons Attribution-ShareAlike terms; preserve attribution when redistributing copied article text. Wikidata's structured data is released under CC0. The cache keeps the source URL and license metadata for Wikidata records. Other web pages saved by JARVIS retain their own source URL and are not assumed to share a common license.
