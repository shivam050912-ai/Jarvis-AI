"""Voice settings and model discovery without changing JARVIS core settings."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class VoiceConfig:
    home: Path
    max_record_seconds: int = 15
    sample_rate: int = 16000

    @classmethod
    def from_environment(cls) -> "VoiceConfig":
        default_home = Path.home() / ".local" / "share" / "jarvis" / "voice"
        raw_home = os.environ.get("JARVIS_VOICE_HOME", str(default_home))
        raw_limit = os.environ.get("JARVIS_VOICE_MAX_RECORD_SECONDS", "15")
        try:
            limit = int(raw_limit)
        except (TypeError, ValueError):
            limit = 15
        limit = max(3, min(limit, 60))
        return cls(home=Path(raw_home).expanduser(), max_record_seconds=limit)

    @property
    def models_dir(self) -> Path:
        return self.home / "models"

    @property
    def cache_dir(self) -> Path:
        return self.home / "cache"

    @property
    def default_vosk_model(self) -> Path:
        return self.models_dir / "vosk-model-small-en-us-0.15"

    @property
    def default_piper_model(self) -> Path:
        return self.models_dir / "en_IN-spicor-medium.onnx"


def _valid_vosk_model(path: Path) -> bool:
    return path.is_dir() and (path / "am" / "final.mdl").is_file()


def find_vosk_model(config: VoiceConfig | None = None) -> Path | None:
    """Find an explicitly configured model, installed default, or old SEIA model."""
    config = config or VoiceConfig.from_environment()
    explicit = os.environ.get("JARVIS_VOSK_MODEL")
    if explicit:
        candidate = Path(explicit).expanduser()
        return candidate if _valid_vosk_model(candidate) else None

    candidates = [
        config.default_vosk_model,
        Path.home() / "models" / "vosk-model-small-en-us-0.15",
        Path.home() / "SEIA" / "models" / "vosk-model-small-en-us-0.15",
        Path.home() / "SEIA" / "vosk-model-small-en-us-0.15",
        Path.home() / "JARVIS" / "models" / "vosk-model-small-en-us-0.15",
        Path("/sdcard/Download/vosk-model-small-en-us-0.15"),
    ]
    for candidate in candidates:
        if _valid_vosk_model(candidate):
            return candidate

    # Old SEIA layouts used several different model folders. Search only that
    # project, and skip its large encyclopedia database and VCS directories.
    legacy_root = Path.home() / "SEIA"
    if legacy_root.is_dir():
        for current, dirs, files in os.walk(legacy_root):
            dirs[:] = [name for name in dirs if name not in {".git", "database", "__pycache__", ".venv"}]
            current_path = Path(current)
            if "final.mdl" in files and current_path.name == "am":
                model_root = current_path.parent
                if _valid_vosk_model(model_root):
                    return model_root
    return None


def find_piper_model(config: VoiceConfig | None = None) -> Path | None:
    """Find the Indian-English Spicor voice model and its JSON sidecar."""
    config = config or VoiceConfig.from_environment()
    explicit = os.environ.get("JARVIS_PIPER_MODEL")
    candidates = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    candidates.extend([
        config.default_piper_model,
        Path.home() / "models" / "en_IN-spicor-medium.onnx",
        Path.home() / "SEIA" / "models" / "en_IN-spicor-medium.onnx",
        Path.home() / "JARVIS" / "models" / "en_IN-spicor-medium.onnx",
    ])
    for candidate in candidates:
        if candidate.is_file() and Path(str(candidate) + ".json").is_file():
            return candidate

    # Support the original NavGurukul filename and any existing local copy.
    for root in (Path.home() / "SEIA", Path.home() / "JARVIS"):
        if not root.is_dir():
            continue
        for candidate in root.glob("**/*spicor*.onnx"):
            if candidate.is_file() and Path(str(candidate) + ".json").is_file():
                return candidate
    return None
