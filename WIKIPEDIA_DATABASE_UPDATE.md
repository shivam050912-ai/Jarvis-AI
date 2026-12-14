# JARVIS public knowledge database updates

The current update design is documented in [`KNOWLEDGE_DATABASE_AND_AUTO_UPDATE.md`](KNOWLEDGE_DATABASE_AND_AUTO_UPDATE.md).

Important storage rule: the updater's default database is JARVIS-owned at
`~/.local/share/jarvis/knowledge/knowledge.db`. It does **not** write to the
legacy `~/SEIA/database/seia.db`; JARVIS can continue reading that legacy
Simple English Wikipedia database as a read-only fallback.

The updater imports newly created **and edited** main-namespace Simple English
Wikipedia pages, plus English labels/descriptions/aliases for linked Wikidata
items. Crossref scholarly records discovered during research are cached locally
and up to 20 stale DOI records are refreshed per scheduled run; abstracts are
not copied. Its first Wikipedia run covers up to 20 days; later runs use the
timestamp of the last successful refresh. A persisted Android JobScheduler
task can run this incremental update approximately every five days.

Manual commands, Android setup, backup behaviour, rate-limit handling and
limitations are described in the linked guide.
