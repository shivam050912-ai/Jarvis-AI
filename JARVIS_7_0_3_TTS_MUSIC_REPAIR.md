# JARVIS 7.0.3 — TTS and Termux Music Repair

## TTS repair
- Restores the previously working SoX input format: 32-bit float PCM.
- Keeps Piper-to-SoX streaming so playback can begin before the entire response is buffered.
- Removes the unsupported speed/silence overrides from the previous experiment.
- The 2–4 second target is not guaranteed: Piper process/model startup remains device-dependent and must be measured on the phone.

## Termux online music playback
- Adds an audio-only `mpv` backend for remote HTTPS streams.
- Uses the existing Audius online catalog and plays the selected stream through mpv.
- Supports pause, resume, next, previous, and stop while the online queue is active.
- Install mpv in Termux with: `pkg install mpv`
- Mainstream/commercial song availability is not guaranteed because the current free catalog is limited; tracks returned by Audius can be played.
- The Android APK's embedded Media3 backend is preserved.

## Validation (historical checkpoint)
- `python -m unittest discover -s tests -q`: 778 tests passed.
- `python -m pytest -q --durations=10`: 778 passed, 91 subtests passed.
- ZIP integrity checked after packaging.

This note records the earlier 778-test checkpoint. The GitHub APK package adds numbered selection, current-track loop, provider-authorized downloads and Android Media3 bridge parity. See `JARVIS_7_0_3_VERIFICATION.txt` for the final package verification record.
