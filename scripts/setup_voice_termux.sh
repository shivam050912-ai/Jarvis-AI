#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

clear
cd "$(dirname "$0")/.." || exit 1
PROJECT_DIR="$PWD"

if [ -z "${PREFIX:-}" ] || [[ "$PREFIX" != *com.termux* ]]; then
    echo "This setup script is intended for Android Termux."
    exit 2
fi

ARCH="$(dpkg --print-architecture 2>/dev/null || true)"
if [ "$ARCH" != "aarch64" ]; then
    echo "This Piper installer currently targets Termux aarch64; detected: ${ARCH:-unknown}."
    echo "The JARVIS text mode remains available; voice setup requires a compatible Piper binary."
    exit 3
fi

echo "[1/5] Installing Termux audio and download utilities..."
pkg update -y
pkg install -y termux-api ffmpeg sox curl unzip python espeak

if ! python -m pip --version >/dev/null 2>&1; then
    echo "Installing pip for the active Termux Python..."
    pkg install -y python-pip
fi

echo
echo "[2/5] Checking the offline Vosk runtime..."
if ! python - <<'PY'
try:
    import vosk
except ImportError:
    try:
        import vosk_termux as vosk
    except ImportError:
        raise SystemExit(1)
if not all(hasattr(vosk, item) for item in ("Model", "KaldiRecognizer", "SetLogLevel")):
    raise SystemExit(2)
PY
then
    echo "Installing the Termux-compatible Vosk runtime from PyPI..."
    python -m pip install --upgrade 'vosk-termux==0.0.2'
fi
python - <<'PY'
try:
    import vosk
except ImportError:
    import vosk_termux as vosk
required = ("Model", "KaldiRecognizer", "SetLogLevel")
missing = [name for name in required if not hasattr(vosk, name)]
if missing:
    raise SystemExit("Vosk runtime is incomplete; missing: " + ", ".join(missing))
print("Vosk runtime ready:", vosk.__name__)
PY

echo
echo "[3/5] Installing or reusing the Termux Piper CLI..."
LEGACY_PIPER=""
for CANDIDATE in "$HOME/SEIA/bin/piper" "$HOME/SEIA/piper" "$HOME/SEIA/tools/piper" "$HOME/JARVIS/tools/piper"; do
    if [ -x "$CANDIDATE" ]; then
        LEGACY_PIPER="$CANDIDATE"
        break
    fi
done

if ! command -v piper >/dev/null 2>&1 && [ -z "$LEGACY_PIPER" ]; then
    ASSET_URL="$(python - <<'PY'
import json
import urllib.request
url = "https://api.github.com/repos/gyroing/piper-tts-for-termux/releases/latest"
request = urllib.request.Request(url, headers={"User-Agent": "JARVIS-Termux-Voice-Setup"})
with urllib.request.urlopen(request, timeout=25) as response:
    release = json.load(response)
assets = [item for item in release.get("assets", []) if item.get("name", "").lower().endswith(".deb")]
preferred = [item for item in assets if "no-espeak" not in item.get("name", "").lower()]
choices = preferred or assets
if not choices:
    raise SystemExit("No .deb asset found in the latest Piper Termux release.")
print(choices[0]["browser_download_url"])
PY
)" || {
        echo "Could not discover a Piper package automatically."
        echo "Open: https://github.com/gyroing/piper-tts-for-termux/releases"
        echo "Download the aarch64 .deb asset and install it with: apt install ./piper-package.deb"
        exit 4
    }
    TEMP_DEB="$(mktemp --suffix=.deb)"
    trap 'rm -f "$TEMP_DEB"' EXIT
    curl -fL --retry 3 --retry-delay 2 "$ASSET_URL" -o "$TEMP_DEB"
    apt install -y -f "$TEMP_DEB"
fi

if ! command -v piper >/dev/null 2>&1 && [ -z "$LEGACY_PIPER" ]; then
    echo "Piper installation did not provide a usable Piper executable."
    exit 5
fi
if command -v piper >/dev/null 2>&1; then
    echo "Using Piper from PATH: $(command -v piper)"
else
    echo "Reusing existing Piper engine: $LEGACY_PIPER"
fi

echo
echo "[4/5] Downloading or reusing offline speech models..."
cd "$PROJECT_DIR" || exit 1
python -m voice.setup_models

echo
echo "[5/5] Verifying voice components..."
python - <<'PY'
from voice.stt import VoskRecognizer, TermuxMicrophone
from voice.tts import PiperSpeaker
VoskRecognizer()._load_model()
TermuxMicrophone().check_available()
PiperSpeaker().check_available()
print("Voice preflight passed: Vosk model, microphone command, Piper model and playback command are present.")
PY

echo
echo "Voice setup finished. Run 'python -u main.py' and type 'voice'."
echo "Install the Termux:API Android companion app from the same source as Termux and grant microphone permission."
