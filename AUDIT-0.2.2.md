# Audit 0.2.2
Finding: the old schema comparison ignored AUTOINCREMENT (reproduced).

Now compared: the full SQL definition of every table and index (keys, unique, foreign-key actions, types, defaults, collations, CHECK, generated columns, STRICT, WITHOUT ROWID). Comments, spacing, keyword case, identifier quoting and column order are ignored, because migration appends columns. An index missing from an existing table is rejected before migration can recreate it.

| Check | Result |
|---|---|
| Python tests (desktop, Python 3.12) | 477 passed |
| Copy of the original Termux database (from the first upload) | Accepted, facts/knowledge row counts kept |
| APK build, emulator, phone | Not run (Android build servers unreachable) |

The current schema has no CHECK constraints; detection is tested by adding one and by comparing two definitions.

Limits: validation is strict. A hand-edited database, or one with extra tables or indexes, is rejected. Stored values are not type-checked beyond SQLite's integrity check. A future schema change needs a migration in `_schema` so older backups still import. Java, manifest, backup rules and workflow logic are unchanged since 0.2.1 except version numbers.
