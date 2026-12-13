# 0.2.2
- Fixed: import accepted structurally different databases (for example `facts` without AUTOINCREMENT).
- Validation now compares the full definition of every table and index, and rejects unexpected objects, missing indexes and non-UTF-8 files.
- Added regression tests. Version updated to 0.2.2.

Earlier changes: CHANGELOG-0.2.1.md
