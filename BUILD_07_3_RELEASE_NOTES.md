# JARVIS Build 07.3 — Multi-Source Local Knowledge

Build 07.3 extends Build 07.2 without changing the locked Build 06 baseline. It adds Crossref as a scholarly discovery source and stores reusable bibliographic metadata in the JARVIS-owned local knowledge database.

## Added

- Crossref scholarly search connector is registered alongside Google, Bing, DuckDuckGo Lite and Wikipedia.
- Crossref search results cache DOI, title, authors, journal, publisher, work type and publication year in the JARVIS knowledge database.
- Local FTS5 retrieval can search cached Crossref records after a web miss.
- Five-day knowledge refresh revalidates up to 20 stale cached Crossref DOI records per run. A temporary Crossref failure is isolated and retried later without blocking Wikipedia/Wikidata refresh.
- Crossref requests are rate-limited to one request per second during parallel query fan-out.
- Abstracts are neither requested nor stored because some may remain copyrighted. Bibliographic metadata is retained with source/DOI provenance.
- TTS suppresses Crossref source-record metadata, DOI strings and provenance; the screen answer remains unchanged.

## Preserved

- TTS answer-only cleanup, local fallback after weak/failed online research, and explicit non-empty fallback responses from Build 07.2.
- JARVIS-owned knowledge DB remains separate from Stack Memory and the research-document index.
- `~/SEIA/database/seia.db` remains a read-only retrieval fallback and is never modified by the updater.
- Build 06 remains a separate locked baseline.
- No personal database, voice model, API credential or runtime cache is included.

## Verification

- unittest: 752 tests passed.
- pytest: 752 passed; 91 subtests passed.
- Python compilation: passed.
- Shell syntax checks: passed.

## Android-only checks still required

- Install/verify Termux:API companion app and Android notification permission.
- Register and observe the persisted five-day JobScheduler task on the actual phone. Android may delay periodic work due to Doze, battery saver, network availability or vendor restrictions.
- Run the first live Wikimedia/Wikidata/Crossref update on the phone.
- Confirm real microphone capture and audible Piper playback.
