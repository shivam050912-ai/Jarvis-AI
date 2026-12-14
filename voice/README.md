# JARVIS Offline Voice

This optional package connects push-to-talk speech input and local neural speech output to the JARVIS CLI. Text/research mode does not require voice packages, a microphone or speech models.

## Components

- **Speech recognition:** Vosk using `vosk-termux` on Android Termux, or the upstream `vosk` Python package on supported desktop Linux environments.
- **Microphone capture:** Termux:API companion app; records a temporary AAC clip.
- **Audio conversion:** FFmpeg converts to mono 16 kHz, 16-bit PCM WAV.
- **Speech synthesis:** Termux-native Piper CLI with the Indian-English Spicor ONNX voice.
- **Playback:** SoX `play`; the Termux Piper CLI outputs 32-bit float raw PCM.

Once the model assets and runtime are installed, recognition and synthesis run locally. JARVIS does not send audio or transcripts to hosted speech or AI services.

## Android/Termux setup

1. Install the Termux:API Android companion app from the same distribution source as Termux. Grant microphone permission to the companion app when Android prompts.
2. Open Termux and run from this project directory:

   ```bash
   bash scripts/setup_voice_termux.sh
   ```

3. The script installs `termux-api`, FFmpeg, SoX, Python and `espeak`; installs the Termux-compatible `vosk-termux` Python runtime when neither Vosk runtime is available; discovers/installs the Termux Piper CLI if needed; downloads or reuses the small English Vosk model and Indian-English Spicor voice; and performs a preflight check.
4. Run `python scripts/check_voice_termux.py` to repeat the preflight, then start `python -u main.py` and type `voice`.

The setup script currently targets 64-bit ARM (`aarch64`) Termux. First-time dependency/model downloads require internet. Model inference and audio generation are local afterward.

## Use

- At the normal `You:` prompt, enter `voice`.
- Press Enter to start recording, speak, and press Enter again to stop. Default maximum recording duration is 15 seconds (configurable up to 60 seconds).
- JARVIS displays the recognized text, processes it through the same `JARVISBrain` used by text mode, prints the answer and speaks it.
- Type text at the voice prompt to submit a typed request and hear the response.
- Type `text` to return to text mode, or `exit` to close JARVIS.

This is manually activated push-to-talk. It is not an always-listening wake-word service. Temporary audio files are deleted after transcription.

## Model discovery and environment variables

JARVIS uses `~/.local/share/jarvis/voice` as its default model/cache directory. It also reuses the existing legacy `~/SEIA` Vosk model and Spicor ONNX + JSON pair when found; the setup script does not move or modify those legacy files.

| Variable | Purpose |
|---|---|
| `JARVIS_VOICE_HOME` | Voice data root (default `~/.local/share/jarvis/voice`) |
| `JARVIS_VOSK_MODEL` | Explicit Vosk model directory containing `am/final.mdl` |
| `JARVIS_PIPER_MODEL` | Explicit Piper `.onnx` voice model path |
| `JARVIS_PIPER_BIN` | Explicit Piper executable path |
| `JARVIS_VOICE_MAX_RECORD_SECONDS` | Recording limit, 3–60 seconds; default 15 |

## Troubleshooting

- `vosk_termux` missing: run `python -m pip install 'vosk-termux==0.0.2'` using the same `python` that launches JARVIS.
- Microphone command missing: install the Termux:API app from the same source as Termux, then `pkg install termux-api` and grant microphone permission.
- FFmpeg missing: `pkg install ffmpeg`.
- Piper missing: rerun `bash scripts/setup_voice_termux.sh`.
- Spicor model missing: rerun `python -m voice.setup_models --spicor-only`.
- Vosk model missing: rerun `python -m voice.setup_models --vosk-only`.
- Run `python scripts/check_voice_termux.py` to report detected commands, runtime and model paths.

## Limitations and third-party licensing

- The default Vosk model is small US English, not a specialist Indian-accent model. Recognition quality depends on accent, microphone, room noise and speaking pace.
- `vosk-termux` 0.0.2 is a third-party Termux adapter (currently beta), listed as Apache-2.0; it is distinct from the upstream Vosk distribution. PyPI currently shows no provenance attestation for the published wheel. Review its project page and package before redistribution.
- The Termux Piper CLI is a third-party Android build. Its release page and license must be reviewed before redistribution.
- The Spicor model publisher identifies the model under AGPL-3.0. Do not include it in a public source ZIP or APK without reviewing the applicable obligations.
- APK-specific permission handling, audio focus, app lifecycle and background operation are not part of this Termux CLI build.

## Local music playback

JARVIS can play music stored on the Android device through the Termux:API media player. Install the Termux:API companion app from the same source as Termux, then run `pkg install termux-api` and `termux-setup-storage` if Android storage has not been granted. Put audio files in `~/storage/music` (normally the phone's Music folder). Set `JARVIS_MUSIC_DIR` to use a different folder.

Supported commands in text or push-to-talk mode: `play music`, `play <song name>`, `pause music`, `resume music`, `next song`, `previous song`, and `stop music`. Song matching uses local filenames; next/previous cycle through matching results for a named song, or the discovered local music library when starting `play music`. Playback confirmations are shown on screen rather than spoken over the song.

Playback requires the Android Termux:API media-player command. Music files are not uploaded or copied by JARVIS. The Termux:API player provides basic play/pause/resume/stop; JARVIS manages next/previous by starting the selected local file.
