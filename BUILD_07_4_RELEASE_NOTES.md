# JARVIS Build 07.4 — Local Music Playback

Build 07.4 adds local music controls to the Build 07.3 source package. The locked Build 06 baseline and all existing research, knowledge, voice and database behavior are preserved.

## Added

- Local audio discovery in `~/storage/music`, `/sdcard/Music` and `/storage/emulated/0/Music`.
- Optional `JARVIS_MUSIC_DIR` override for a different local music directory.
- Filename-based song selection and a local playback queue.
- Text and push-to-talk commands: `play music`, `play <song name>`, `pause music`, `resume music`, `next song`, `previous song`, and `stop music`.
- Playback confirmations remain on screen so JARVIS does not speak over a playing song.
- Playback uses the Termux:API embedded media player. No music files are uploaded or copied.

## Preserved

- Build 07.3 research, local knowledge, automatic-update, TTS/STT and database behavior.
- Legacy `~/SEIA` data and the separately locked Build 06 baseline are not modified.
- No paid service or hosted AI API is introduced.

## Device setup and limitations

- Install the Termux:API companion Android app from the same distribution source as Termux.
- Install its command package with `pkg install termux-api`.
- Run `termux-setup-storage` and grant storage permission if local Music files are not visible.
- Playback requires `termux-media-player`; it uses Android's Termux:API embedded media player, not Spotify or another external music app.
- Song matching is based on local filenames. The player must be tested on the actual phone for storage permissions, audio output and Android audio-focus behavior.

## Verification

- unittest: 757 tests passed.
- pytest: 757 passed; 91 subtests passed.
- Android playback, microphone-triggered playback and physical speaker output still require on-device verification.
