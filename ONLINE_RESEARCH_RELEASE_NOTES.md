# JARVIS Search Engine — Build 03 Release Notes

## Build 03: general search pipeline and result interaction

Build 03 changes the project from an answer-first set of repairs into a traditional-search workflow. It removes seeded built-in topic answers and selected-subject query shortcuts, and adds observable search actions and maintenance paths.

### Search and query processing

- Removed the default `built_in` knowledge answer seed and migrate/delete legacy rows marked `source='built_in'` when the knowledge database initializes. User-taught and verified-research records remain separate; new knowledge saves accept only those explicit source types.
- Removed topic-specific special query/alias templates from query intelligence and local encyclopedia routing. Query expansions are based on grammar and intent classes, not a hard-coded answer for an individual subject.
- Added a numbered SERP mode: `search <query>` shows result titles, snippets, URLs, providers, relevance and limited publisher metadata signals.
- Added `open <number>` to fetch a selected result through the validated transport, prevent cross-host redirects, verify the fetched body against the original query, and index only a relevant page.
- Added `search local <query>` to display BM25-ranked passages from the local research index without any network/provider call.
- Search operators are kept intact for providers. Local checks enforce supported `site:`, `filetype:`, `intitle:`, `intext:`, `inurl:` and `-excluded-term` conditions. Date and related/cache operators remain provider-dependent.
- URL normalization removes tracking parameters; cross-provider URL duplicates and likely cross-domain syndicated copies are collapsed heuristically.

### Crawl, extraction and index lifecycle

- Added a bounded breadth-first, same-host crawler with robots.txt checks, maximum depth/page/link/byte/time limits, validated public-IP transport and cross-host redirect rejection.
- Extracted HTML now includes headings, paragraphs, list items, table rows, links, canonical URL, author/date/language metadata and HTTP validators.
- Added ETag/Last-Modified conditional refresh. HTTP 304 updates the last-checked timestamp without rewriting page text or chunks. A refresh that fails relevance checks preserves the previous indexed copy.
- Maintained a separate derived SQLite FTS5/BM25 index with lexical fallback for Android SQLite builds without FTS5.
- Added user commands `index status` and `refresh index`.

### Evidence and answer integrity

- Search evidence uses normalized topic terms on both query and passage sides, preserving fuzzy retrieval without creating subject-specific answer aliases.
- Metadata labels such as page description/abstract can be used as evidence only when the text itself passes topic-aware definition checks.
- Search result metadata or a popular domain is not treated as proof of truth. Weak evidence still results in abstention.
- Personal Stack Memory is kept out of public web requests and does not silently replace public factual answers.

### Verification performed in the build environment

- Python bytecode compilation: PASS.
- Full `unittest` suite: see `BUILD_VERIFICATION.txt` for the exact count.
- Full `pytest` suite: see `BUILD_VERIFICATION.txt` for the exact count.
- Tests use controlled providers/pages and local temporary databases. They do **not** certify live Google/Bing/DDG availability, Android mobile-network behaviour, ranking quality across the web, or a real-world accuracy percentage.

## Known limitations

This is not Google's global crawler, index, ranking system or infrastructure. The public HTML providers can be blocked or change markup. JARVIS has no global link graph/PageRank, no comprehensive language-aware semantic ranking, no broad JSON-LD/PDF/JavaScript rendering, and only bounded crawl/refresh. The 100-query benchmark is a human-review prompt suite; live results still need relevance, answer, source and latency judgements on Termux.
