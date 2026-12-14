# JARVIS Build 07 — Offline STT + TTS Integration

## Preserved baseline

Build 06 remains the separately locked stable text/search baseline. This package is a distinct working copy. It does not change the JARVIS Stack Memory schema, the legacy `~/SEIA/database/seia.db`, or other projects.

## Voice architecture

1. The user manually starts a recording in voice mode.
2. Termux:API records a temporary AAC clip.
3. FFmpeg converts it to mono 16 kHz PCM WAV.
4. Vosk runs locally using `vosk-termux` on Termux or upstream `vosk` where supported.
5. The transcript is passed to the existing `JARVISBrain.process()` method.
6. Piper generates Indian-English Spicor speech locally; SoX plays the raw float audio.
7. Temporary audio files are removed after transcription.

Voice is manually activated push-to-talk. It does not continuously listen for a wake word.

## Runtime compatibility repair

The earlier Build 07 setup script requested the `espeak-ng` package name, which is not available in the user's current Termux repository. The corrected Termux setup installs the available `espeak` package. It also installs `vosk-termux` when neither upstream `vosk` nor the Termux adapter is importable, verifies its Model/Recognizer APIs, and exercises model loading during preflight.

The STT loader tries upstream `vosk` first and falls back to `vosk_termux`. This is covered by automated unit tests. The user's Android test has separately confirmed that the Termux adapter imports and that the existing Vosk model loads in the active Termux Python 3.14 environment.

## External resources and licenses

- Vosk model: Alpha Cephei `vosk-model-small-en-us-0.15` — https://alphacephei.com/vosk/models
- Termux Vosk adapter: `vosk-termux` 0.0.2 on PyPI (Beta, Apache-2.0; wheel currently has no provenance attestation) — https://pypi.org/project/vosk-termux/
- Termux Piper CLI: https://github.com/gyroing/piper-tts-for-termux/releases
- Indian-English Spicor model: https://piperhub.org/model/spicor-english-in-medium/
- Termux microphone command: https://github.com/termux/termux-api-package/blob/master/scripts/termux-microphone-record.in

The source ZIP does not include external runtime binaries or model weights. Third-party licenses apply independently. Review all terms before redistributing models or binaries with another package or an APK.

## Validation boundary

Automated tests validate control flow, runtime selection, model-path discovery and mocked audio interactions. Device-side checks have confirmed a Vosk-Termux import, Vosk model load, Spicor model discovery and successful completion of the PiperSpeaker speak call. The final package environment cannot itself verify the user's Android microphone permission, actual captured speech transcription, speaker audibility, voice naturalness, latency or recognition accuracy. Run `python scripts/check_voice_termux.py` and a real voice session on-device for those checks.

## Additional query-routing repair

Build 07 also includes a general calculator/query-privacy correction found during voice-flow checks. It recognizes common spoken arithmetic such as “what will we four plus six” and no longer treats an ordinary public question containing only “we/our” as a request for personal memory. Explicit recall and personal-memory phrasing remains locally protected.
