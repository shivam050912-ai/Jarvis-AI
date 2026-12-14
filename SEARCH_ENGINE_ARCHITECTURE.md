# JARVIS Search Engine Architecture — Build 03

## Goal and boundary

JARVIS is an independent, local-first search and research system for private Android/Termux use. It implements observable search-engine behaviours: query processing, multi-provider discovery, result filtering/ranking, page opening, bounded site crawling, document extraction, local indexing, passage retrieval, and source-backed research reports. It does **not** reproduce Google's private ranking code, data centres, global crawler, or complete web index. It cannot return Google's full global coverage from a phone.

## End-to-end request flow

1. **Conversation and privacy gate** — handle greetings, simple conversation, calculations, unsupported/noisy queries, and personal-memory requests. Private Stack Memory is not sent to public providers.
2. **Query understanding** — preserve the original query, normalize natural-language wording, detect ambiguity/freshness, conservatively handle spelling, and generate bounded generic variants. There are no subject-specific answer maps or selected-topic answer templates.
3. **Local retrieval** — stable public questions can use verified local knowledge, the local encyclopedia database, and previously researched documents. User-taught Stack Memory is restricted to personal/explicit recall paths. Explicit online/fresh research bypasses stale local factual content.
4. **Web discovery** — query Google, Bing, DuckDuckGo Lite, and Wikipedia connectors in parallel. The Google connector uses best-effort public HTML parsing, not a Google API or private endpoint. Provider failures are isolated and reported.
5. **Search results page (SERP)** — combine bounded query variants; validate URLs; apply lexical, phrase, proximity, field, and exclusion checks; normalize tracking URLs; collapse URL duplicates and likely syndicated copies; rank by relevance, metadata completeness, and host diversity. `search <query>` prints numbered title/snippet/URL/provider results.
6. **Open a result** — `open <number>` fetches the selected result through the DNS-pinned HTTP transport, blocks cross-host redirects, checks the fetched body against the original search query, and stores only relevant extracted pages in the local document index.
7. **Crawl and extraction** — research can expand accepted results through a bounded breadth-first same-host crawl. The crawler observes robots.txt, limits pages/depth/links/bytes/time, and rejects cross-host links/redirects. Extraction includes titles, descriptions, headings, paragraphs, list items, table rows, links, author/date/language metadata, canonical URLs, and HTTP validators.
8. **Document store and index** — structured pages are chunked and stored in the canonical JARVIS document tables. A separate derived SQLite FTS5/BM25 index ranks passages (title 8, section 5, heading path 4, body 1). If Android SQLite has no FTS5, bounded lexical retrieval remains available.
9. **Evidence and synthesis** — extracted passages are topic/section matched; claims, repetitions, and potential contradictions are analysed; evidence-backed extractive answers are synthesized. Weak evidence leads to abstention, not a fabricated answer. A source's domain and metadata are signals, not proof of truth.
10. **Research reports and maintenance** — `research <query>` creates a deeper report; `save report` writes a `.txt` file. `index status` reports local index state. `refresh index` uses ETag/Last-Modified conditional requests when present and preserves the previous indexed page if a refresh is invalid or irrelevant.

## Search command surface

- `search <query>` — numbered web results (title, snippet, URL, provider, relevance and descriptive publisher signals).
- `search local <query>` — ranked passages from the local FTS5/BM25 research index; this command never calls public web providers.
- `open <number>` — open and verify a result from the most recent SERP, then add it to the local index.
- `research <query>` — multi-source extraction, analysis, verification workflow and a structured text report.
- `index status` — document/passages counts and stale-document count.
- `refresh index` — refresh up to ten stale documents per invocation.
- `site:`, `filetype:`, `intitle:`, `intext:`, `inurl:` and negative `-term` filters are preserved for providers and enforced locally where result metadata is available. `before:`, `after:`, `related:` and `cache:` are passed through to providers; local date filtering is not guaranteed because some providers do not expose reliable dates.

## Important implementation components

- `core/brain.py` — command handling, privacy boundary, SERP output, result opening, local-first routing.
- `intelligence/research_intelligence.py` — generic query parsing, operator parsing, token normalization, safe query expansion.
- `tools/search/manager.py` — parallel provider fan-out and connector error isolation.
- `tools/search/google.py`, `bing.py`, `duckduckgo.py`, `wikipedia.py` — discovery connectors.
- `tools/search/quality.py` — URL validation, query-to-result relevance, operator constraints, URL normalization and near-duplicate checks.
- `tools/search/transport.py` — DNS-pinned public HTTP transport, size limits and conditional request headers.
- `tools/search/extractor.py` — bounded HTML extraction, same-host redirect guard and page metadata.
- `intelligence/crawler.py` — bounded robots-aware same-host BFS crawling.
- `intelligence/document_store.py` — canonical document/chunk storage and separate FTS5/BM25 search index.
- `intelligence/research_engine.py` — search SERP, deep research, crawl integration and stale-page refresh.
- `intelligence/source_quality.py` — transparent publisher/metadata signals, not a truth classifier.
- `intelligence/search_benchmark.py` and `benchmarks/search_quality_suite.json` — retrieval metrics and 100-query human-review prompts.

## Current limits — explicitly not completed

1. **No global crawler/index.** Search discovery still depends on external public providers; JARVIS only crawls a small same-host neighborhood of accepted seed pages. It cannot cover the web like Google.
2. **Provider fragility.** The Google HTML connector can be blocked by CAPTCHA, rate limits, region changes or markup changes. Bing/DDG HTML connectors can also change. No key/API means availability is not guaranteed.
3. **Not a full ranking model.** Ranking is deterministic lexical/field/proximity/metadata logic. No large-scale link graph/PageRank, click feedback, neural semantic ranker, personalisation or continuously tuned model exists.
4. **Limited extraction.** HTML tables/rows, lists and common metadata are extracted; broad JSON-LD/schema.org coverage, JavaScript-rendered pages, PDFs, images/OCR, and every language are not implemented.
5. **Limited freshness.** ETag/Last-Modified conditional refresh is used when available, but not every site supplies validators; automatic background crawling/refresh is not running.
6. **Source credibility.** Domain namespaces and metadata completeness are descriptive signals only. Editorial ownership and independence are not verified; duplicated/syndicated copy detection is heuristic.
7. **Live quality is not yet measured.** The 100 prompts are a review set, not judged gold labels. Unit tests and synthetic examples do not prove live accuracy. Real Android/Termux provider results still need to be inspected and manually judged.
8. **No accuracy promise.** There is no 90%, 95%, or 100% real-world answer-accuracy claim.

## Data and privacy boundaries

- No database, WAL/SHM sidecar, credentials, private notes, or user-taught content is bundled in the source ZIP.
- Stack Memory and local knowledge remain in the configured application database. The derived research index is separate.
- Private/personal queries are blocked from public search routing; public web results are not allowed to silently overwrite personal Stack Memory.
- No hosted AI model, paid search API, or third-party AI inference API is required.
- Voice/STT/TTS and Android APK integration are outside this build; core search quality remains the priority.

## Benchmark interpretation

`SearchBenchmark` computes Precision@k, MRR and nDCG@k only after reviewers record judged relevant result IDs/URLs. The 100-query suite guides manual live tests, but it is not a truth dataset. Retrieval relevance, factual correctness, citation support, latency and provider failure rates must be evaluated separately.
