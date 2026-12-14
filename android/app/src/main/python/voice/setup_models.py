"""Download small offline speech models into the user's JARVIS voice data folder."""

from __future__ import annotations

import argparse
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from voice.config import VoiceConfig, find_piper_model, find_vosk_model

VOSK_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
SPICOR_MODEL_URL = (
    "https://huggingface.co/navgurukul-ai-labs/text-to-speech-en-IN-piper/resolve/main/"
    "en_IN-dataset%3Dspicor-english-base%3Dljspeech-epochs%3D1089.onnx"
)
SPICOR_CONFIG_URL = SPICOR_MODEL_URL + ".json"


def download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".download")
    request = urllib.request.Request(url, headers={"User-Agent": "JARVIS-Voice-Setup/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=45) as response, temporary.open("wb") as output:
            total = int(response.headers.get("Content-Length", "0") or 0)
            received = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
                received += len(chunk)
                if total:
                    percent = received * 100 // total
                    print(f"\rDownloading {destination.name}: {percent:3d}%", end="", flush=True)
        if total and received != total:
            raise RuntimeError(f"Incomplete download for {destination.name}: {received}/{total} bytes")
        if received < 1024:
            raise RuntimeError(f"Downloaded file is unexpectedly small: {destination.name}")
        temporary.replace(destination)
        print(f"\nSaved {destination} ({received // (1024 * 1024)} MiB)")
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def install_vosk(models_dir: Path) -> None:
    config = VoiceConfig(home=models_dir.parent)
    existing = find_vosk_model(config)
    if existing is not None:
        print(f"Reusing existing offline Vosk model: {existing}")
        return
    model_dir = models_dir / "vosk-model-small-en-us-0.15"
    marker = model_dir / "am" / "final.mdl"
    if marker.is_file():
        print(f"Vosk model already installed: {model_dir}")
        return
    with tempfile.TemporaryDirectory(prefix="jarvis-vosk-") as temporary:
        archive = Path(temporary) / "vosk-model.zip"
        download(VOSK_URL, archive)
        with zipfile.ZipFile(archive) as package:
            safe_root = Path(temporary).resolve()
            for member in package.infolist():
                target = (safe_root / member.filename).resolve()
                if target != safe_root and safe_root not in target.parents:
                    raise RuntimeError("The Vosk model archive contains an unsafe path.")
            package.extractall(safe_root)
        extracted = safe_root / "vosk-model-small-en-us-0.15"
        if not (extracted / "am" / "final.mdl").is_file():
            raise RuntimeError("The downloaded Vosk archive did not contain a valid model.")
        if model_dir.exists():
            shutil.rmtree(model_dir)
        models_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(extracted), str(model_dir))
    print(f"Installed offline Vosk model: {model_dir}")


def install_spicor(models_dir: Path) -> None:
    voice_config = VoiceConfig(home=models_dir.parent)
    existing = find_piper_model(voice_config)
    if existing is not None:
        print(f"Reusing existing Indian-English Piper voice: {existing}")
        return
    model = models_dir / "en_IN-spicor-medium.onnx"
    config = Path(str(model) + ".json")
    if model.is_file() and config.is_file() and model.stat().st_size > 1_000_000:
        print(f"Indian-English Spicor model already installed: {model}")
        return
    download(SPICOR_MODEL_URL, model)
    download(SPICOR_CONFIG_URL, config)
    if model.stat().st_size < 1_000_000:
        raise RuntimeError("The Spicor model download is incomplete or invalid.")
    import json
    metadata = json.loads(config.read_text(encoding="utf-8"))
    sample_rate = metadata.get("audio", {}).get("sample_rate")
    if not isinstance(sample_rate, int) or not 8000 <= sample_rate <= 48000:
        raise RuntimeError("The Spicor voice configuration is missing a valid audio sample rate.")
    print(f"Installed Piper Indian-English voice ({sample_rate} Hz): {model}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vosk-only", action="store_true", help="Download only the offline Vosk model")
    parser.add_argument("--spicor-only", action="store_true", help="Download only the Piper Spicor voice")
    args = parser.parse_args()
    config = VoiceConfig.from_environment()
    config.models_dir.mkdir(parents=True, exist_ok=True)

    if args.spicor_only:
        install_spicor(config.models_dir)
    elif args.vosk_only:
        install_vosk(config.models_dir)
    else:
        install_vosk(config.models_dir)
        install_spicor(config.models_dir)

    print("\nVoice model setup complete. Both models run locally on this device.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
