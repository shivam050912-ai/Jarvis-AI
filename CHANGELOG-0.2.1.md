# 0.2.1
## Fixed
- Import accepted incomplete databases. Now the full schema is checked on a staging copy, then swapped in atomically.
- Commands typed during `learn` could be saved as answers.
- Android backup was enabled. Cloud backup and device transfer are now excluded.
- App reported version 0.1.0 while Gradle said 0.2.0.
- Export over a larger file could leave old bytes behind.
- Temporary database copy stayed in cache after a failed export/import.
- Loading indicator could stop while work was still queued.
- Errors on the Settings screen were not visible.
- `exit` claimed JARVIS was shutting down although the app stayed open.
- A damaged database could make the startup backup fail; unreadable session state could block startup.
## Added
- `=` prefix to save a learning answer exactly as written.
- Dates on messages; only 5 internal backups kept per type.
- 10 bridge and configuration tests.
