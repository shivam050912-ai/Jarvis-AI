# JARVIS 7.0.3 Performance and Voice Fixes

This patch improves the Termux runtime without changing the Android app's Media3 player or the user's legacy `~/SEIA` voice models.

## Changes
- Normal single-question research uses one focused search query instead of up to four variants. Explicit comparison and deep-research requests retain multi-query planning.
- Normal questions fetch at most three pages and skip same-site crawling; explicit broad research retains its deeper workflow.
- Single-source answers remain visible and are labelled `Source coverage: 1 source (not independently verified).` They are not suppressed.
- Voice mode loads the Vosk model before the first recording, avoiding model initialization being added to the first transcription.
- Voice mode no longer prints a provisional single-provider answer twice.
- TTS skips the source-coverage status line while preserving the actual answer.

## Validation
- `python -m unittest discover -s tests -q`: 775 tests passed.
- `python -m pytest -q`: 775 passed, 91 subtests passed.

## Limitations
The Vosk model and Android microphone pipeline are device-dependent. Preloading moves model startup to voice-mode entry; it does not guarantee every utterance will transcribe within 5–10 seconds. Benchmark on the phone after installing this patch.
