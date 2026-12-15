# JARVIS Music

## Online providers and playback

- `AudiusProvider` uses Audius read-only search/trending and `/tracks/{id}/stream` endpoints. Audius tracks are stream-only in JARVIS.
- `JamendoProvider` uses the official Jamendo Tracks API and requires the project owner's developer client ID in `JARVIS_JAMENDO_CLIENT_ID`. It maps streaming URLs separately from `audiodownload` and `audiodownload_allowed`; a download is offered only when the provider explicitly authorizes it and the URL passes HTTPS validation.
- `OnlineMusicCatalog` aggregates providers and tolerates individual provider failures.
- More than one match produces a numbered selection list; JARVIS does not start a random first result. Enter a number to play it. `:options` redisplays the list. `search song <name>` also allows numbered selection without auto-playing.
- `AndroidMedia3Backend` sends a queue to the in-app Media3 `MediaSessionService`. Android controls include previous, pause, resume, next, stop and repeat-one.
- Android provider-authorized downloads use `DownloadManager` and save under `Music/JARVIS Downloads`. The Termux MPV backend can save provider-authorized tracks under `~/storage/music/JARVIS Downloads` (or `~/JARVIS_Music_Downloads` if shared storage is unavailable), with an attribution sidecar.

Catalog results are not a guarantee that every commercial recording is available. JARVIS does not scrape restricted sources or bypass provider download restrictions.

## Termux CLI

- Online streaming uses MPV when installed (`pkg install mpv`).
- Local-file playback remains available through `termux-media-player` with `play local music` or `play local <song>`.

## Commands

- `play <song>`: search and play; when several tracks match, choose a numbered result.
- `play music`: show trending choices (or play the only returned result).
- `search song <name>`: show matches; enter a number to play one.
- `:options`: redisplay the current result list.
- `:loop`: toggle repeat-one for the current online track.
- `:download`: download only the currently selected track when the provider explicitly allows it.
- `pause music`, `resume music`, `next song`, `previous song`, `stop music`.
- `play local music`, `play local <song>`: optional Termux-only local playback.
