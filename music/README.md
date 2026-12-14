# JARVIS Music

## Online-first design

- `AudiusProvider` uses Audius read-only search/trending and `/tracks/{id}/stream` endpoints.
- `JamendoProvider` uses the official Jamendo Tracks API and only consumes its `audio` stream field; it requires the project's own Jamendo developer client ID in `JARVIS_JAMENDO_CLIENT_ID`.
- `OnlineMusicCatalog` aggregates providers and tolerates an individual provider being unavailable.
- `MusicPlayer` owns the playlist and routes play/pause/resume/next/previous/stop.
- `AndroidMedia3Backend` sends a queue to the app's embedded `Media3` `MediaSessionService` through Chaquopy.

JARVIS does not download audio to device storage. The Media3 player buffers audio during streaming as part of normal playback. Provider search results are not a guarantee that every commercial recording is available. Unsupported or unlicensed sources are not scraped or extracted.

## Termux CLI

Termux:API's `termux-media-player play` command accepts a local file path. Therefore the CLI reports online matches but does not pretend to stream them. Use `play local music` or `play local <song>` for the legacy local-file mode in Termux. The Android APK uses its embedded Media3 engine and does not need an external player app.

## Commands

- `play <song>`: search online providers and play in the Android app.
- `play music`: play the provider's trending queue.
- `search song <name>`: show matches without starting playback.
- `pause music`, `resume music`, `next song`, `previous song`, `stop music`.
- `play local music`, `play local <song>`: optional Termux-only local playback.
