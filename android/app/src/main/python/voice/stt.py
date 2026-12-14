"""Offline Vosk speech recognition fed by the Termux:API microphone recorder."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Callable

from voice.config import VoiceConfig, find_vosk_model
from voice.errors import VoiceError


def _import_vosk_runtime():
    """Load upstream Vosk or the Android Termux-compatible runtime."""
    try:
        import vosk
        return vosk
    except ImportError as upstream_error:
        try:
            import vosk_termux
            return vosk_termux
        except ImportError as termux_error:
            raise ImportError(
                "Neither 'vosk' nor 'vosk_termux' is installed. "
                "On Termux install it with: python -m pip install vosk-termux"
            ) from termux_error


class TermuxMicrophone:
    """Record AAC from Android's microphone and convert it to Vosk PCM WAV."""

    def __init__(self, config: VoiceConfig | None = None):
        self.config = config or VoiceConfig.from_environment()

    def check_available(self) -> None:
        if not shutil.which("termux-microphone-record"):
            raise VoiceError(
                "The Termux:API microphone command is missing. Install the Termux:API app "
                "from the same source as Termux, then run: pkg install termux-api."
            )
        if not shutil.which("ffmpeg"):
            raise VoiceError("FFmpeg is missing. Install it with: pkg install ffmpeg")

    def record_wav(self, input_fn: Callable[[str], str] = input) -> Path:
        recorder = shutil.which("termux-microphone-record")
        ffmpeg = shutil.which("ffmpeg")
        if not recorder:
            raise VoiceError(
                "The Termux:API microphone command is missing. Install the Termux:API app "
                "from the same source as Termux, then run: pkg install termux-api."
            )
        if not ffmpeg:
            raise VoiceError("FFmpeg is missing. Install it with: pkg install ffmpeg")

        self.config.cache_dir.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(
            prefix="jarvis-mic-", suffix=".m4a", dir=self.config.cache_dir, delete=False
        )
        audio_path = Path(handle.name)
        handle.close()
        audio_path.unlink(missing_ok=True)
        wav_path = audio_path.with_suffix(".wav")

        completed = False
        try:
            start = subprocess.run(
                [
                    recorder, "-f", str(audio_path), "-l",
                    str(self.config.max_record_seconds), "-e", "aac",
                    "-r", str(self.config.sample_rate), "-c", "1",
                ],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            if start.returncode != 0:
                detail = (start.stderr or start.stdout or "").strip()
                raise VoiceError(
                    "Android microphone recording could not start. Check microphone permission "
                    "for Termux:API." + (f" Details: {detail}" if detail else "")
                )

            try:
                input_fn(
                    f"Recording... speak now, then press Enter to stop "
                    f"(maximum {self.config.max_record_seconds} seconds). "
                )
            finally:
                subprocess.run(
                    [recorder, "-q"], capture_output=True, text=True,
                    timeout=10, check=False,
                )

            if not audio_path.is_file() or audio_path.stat().st_size < 512:
                raise VoiceError(
                    "No usable microphone audio was recorded. Check Termux:API permission "
                    "and try speaking closer to the microphone."
                )

            conversion = subprocess.run(
                [
                    ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(audio_path), "-ar", str(self.config.sample_rate),
                    "-ac", "1", "-c:a", "pcm_s16le", str(wav_path),
                ],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if conversion.returncode != 0 or not wav_path.is_file():
                detail = (conversion.stderr or "").strip()
                raise VoiceError(
                    "The recorded audio could not be converted for speech recognition."
                    + (f" Details: {detail}" if detail else "")
                )
            completed = True
            return wav_path
        except (OSError, subprocess.TimeoutExpired) as error:
            raise VoiceError(f"Microphone recording failed: {error}") from error
        finally:
            audio_path.unlink(missing_ok=True)
            if not completed:
                wav_path.unlink(missing_ok=True)


class VoskRecognizer:
    """Load Vosk once and transcribe 16 kHz mono PCM audio fully offline."""

    def __init__(self, config: VoiceConfig | None = None, model=None):
        self.config = config or VoiceConfig.from_environment()
        self._model = model

    def _load_model(self):
        if self._model is not None:
            return self._model
        model_path = find_vosk_model(self.config)
        if model_path is None:
            raise VoiceError(
                "The offline Vosk model was not found. Run: bash scripts/setup_voice_termux.sh "
                "or set JARVIS_VOSK_MODEL to the folder containing the Vosk model."
            )
        try:
            vosk = _import_vosk_runtime()
            Model, SetLogLevel = vosk.Model, vosk.SetLogLevel
        except (ImportError, AttributeError) as error:
            raise VoiceError(
                "The Vosk runtime is unavailable or incomplete. On Termux run: "
                "python -m pip install vosk-termux"
            ) from error
        try:
            SetLogLevel(-1)
            self._model = Model(str(model_path))
        except Exception as error:
            raise VoiceError(f"Vosk could not load its model at {model_path}: {error}") from error
        return self._model

    def check_available(self) -> None:
        model_path = find_vosk_model(self.config)
        if model_path is None:
            raise VoiceError(
                "The offline Vosk model was not found. Run: bash scripts/setup_voice_termux.sh "
                "or set JARVIS_VOSK_MODEL to the folder containing the Vosk model."
            )
        try:
            _import_vosk_runtime()
        except ImportError as error:
            raise VoiceError(str(error)) from error

    def transcribe_wav(self, wav_path: str | Path) -> str:
        path = Path(wav_path)
        if not path.is_file():
            raise VoiceError(f"Audio file not found: {path}")
        try:
            with wave.open(str(path), "rb") as audio:
                if audio.getnchannels() != 1 or audio.getsampwidth() != 2:
                    raise VoiceError("Vosk input must be mono, 16-bit PCM WAV audio.")
                vosk = _import_vosk_runtime()
                recognizer = vosk.KaldiRecognizer(self._load_model(), audio.getframerate())
                recognizer.SetWords(False)
                while True:
                    frames = audio.readframes(4000)
                    if not frames:
                        break
                    recognizer.AcceptWaveform(frames)
                result = json.loads(recognizer.FinalResult())
        except VoiceError:
            raise
        except (ImportError, OSError, ValueError, wave.Error, json.JSONDecodeError) as error:
            raise VoiceError(f"Speech recognition failed: {error}") from error
        text = result.get("text", "")
        return text.strip() if isinstance(text, str) else ""

    def listen(self, input_fn: Callable[[str], str] = input) -> str:
        self._load_model()
        microphone = TermuxMicrophone(self.config)
        wav_path = microphone.record_wav(input_fn=input_fn)
        try:
            return self.transcribe_wav(wav_path)
        finally:
            wav_path.unlink(missing_ok=True)
