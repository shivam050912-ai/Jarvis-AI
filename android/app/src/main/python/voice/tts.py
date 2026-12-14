"""Offline Indian-English neural speech synthesis using Piper for Termux."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from voice.config import VoiceConfig, find_piper_model
from voice.errors import VoiceError


def prepare_speech_text(text: str, max_chars: int = 2400) -> str:
    """Extract answer prose for TTS without reading research provenance.

    The on-screen answer is deliberately untouched. This function only strips
    presentation/source metadata from the text handed to the speech engine.
    """
    import re

    value = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not value:
        return ""

    source_section = re.compile(
        r"^\s*(?:sources?|references?|citations?|bibliography|source list)"
        r"(?:\s+(?:used|consulted|for this answer))?"
        r"(?:\s*\(\d+\))?\s*:.*$",
        re.IGNORECASE,
    )
    metadata_heading = re.compile(
        r"^\s*(?:research plan|planned questions|queries attempted|"
        r"search results returned|pages processed|documents stored|"
        r"research dimensions|coverage goals|research findings overview|"
        r"research synthesis|evidence-based findings(?:\s*\([^)]*\))?|"
        r"synthesized repeated findings|synthesized potential conflicts|"
        r"evidence candidates extracted|unique exact claims|"
        r"claims repeated across pages|potential contradictions detected|"
        r"verification status summary|research limitations|"
        r"search provider errors|rejected search results)\s*:?\s*$",
        re.IGNORECASE,
    )
    discard_section_heading = re.compile(
        r"^\s*(?:research dimensions|coverage goals|research findings overview|"
        r"research limitations|verification status summary|"
        r"search provider errors|rejected search results)\s*:?\s*$",
        re.IGNORECASE,
    )
    resume_answer_section = re.compile(
        r"^\s*(?:research synthesis|evidence-based findings(?:\s*\([^)]*\))?|"
        r"synthesized repeated findings|synthesized potential conflicts)\s*:?\s*$",
        re.IGNORECASE,
    )
    metadata_line = re.compile(
        r"^\s*(?:source(?:\s+url|\s+title)?|reference|citation|"
        r"evidence source|first claim source|second claim source|"
        r"source independence|stored research|research metadata|"
        r"search provider errors|rejected search results|research plan|"
        r"planned questions|queries attempted|search results returned|"
        r"pages processed|documents stored|evidence candidates extracted|"
        r"unique exact claims|claims repeated across pages|"
        r"potential contradictions detected|source material only|"
        r"editorial independence|cross-site support|"
        r"the matching definition was found|source coverage: 1 source|this definition is based on a single source|"
        r"processed \d+ documents?|stored research is available|"
        r"no pages were successfully stored|appears on \d+ distinct pages?)\s*:",
        re.IGNORECASE,
    )
    status_line = re.compile(
        r"^\s*(?:processed \d+ documents? from \d+ attempted pages|"
        r"source material only;|editorial independence was not|"
        r"cross-site support:|the matching definition was found across|"
        r"source coverage: 1 source|this definition is based on a single source|"
        r"stored research is available for local retrieval|"
        r"no pages were successfully stored|"
        r"appears on \d+ distinct page(?:\(s\))?;)",
        re.IGNORECASE,
    )
    attribution_line = re.compile(
        r"^\s*(?:from stored research material(?:\s*\([^)]*\))?|"
        r"from the local simple english wikipedia article\b|"
        r"from the local simple english wikipedia database\b|"
        r"from saved verified local knowledge\b|"
        r"from (?:my )?(?:private )?stack memory\b|"
        r"from stack memory\b|from wikidata\b|from crossref\b|"
        r"scholarly record\s*:|local source\s*:?)",
        re.IGNORECASE,
    )
    answer_header = re.compile(
        r"^\s*(?:scholarly record|online research (?:answer|summary(?:\s*\([^)]*\))?)|"
        r"[^:\n]{1,100}\s+\(local knowledge\))\s*:?\s*$",
        re.IGNORECASE,
    )

    lines = []
    in_metadata_section = False
    discard_section = False
    for raw_line in value.split("\n"):
        line = raw_line.strip()
        if not line:
            if lines and lines[-1] != "":
                lines.append("")
            continue
        if source_section.match(line):
            # Source lists are always trailing provenance, not spoken content.
            break
        if discard_section:
            if resume_answer_section.match(line):
                discard_section = False
            else:
                continue
        if discard_section_heading.match(line):
            discard_section = True
            in_metadata_section = False
            continue
        if metadata_heading.match(line):
            in_metadata_section = True
            continue
        if answer_header.match(line):
            continue
        if in_metadata_section:
            # Resume when a new substantive section begins. Research metadata
            # lists are normally contiguous and have no sentence-style heading.
            if re.match(r"^#{1,6}\s+", line):
                in_metadata_section = False
            elif metadata_line.match(line):
                continue
            else:
                in_metadata_section = False
        if metadata_line.match(line) or status_line.match(line) or attribution_line.match(line):
            continue
        if re.match(r"^\s*(?:section|pages?\s+processed|documents?\s+stored)\s*:", line, re.I):
            continue
        lines.append(line)

    value = "\n".join(lines)
    # Some research formatters append compact provenance to the same line as
    # the final sentence ("Answer. Sources: ..."). Strip that trailing tail.
    value = re.sub(
        r"(?i)\s+(?:sources?|references?|citations?)"
        r"(?:\s+(?:used|consulted|for this answer))?\s*:\s*.*$",
        "", value, flags=re.MULTILINE,
    )
    # Remove markdown links entirely: their labels are commonly source titles.
    value = re.sub(r"!?\[[^\]]*\]\(https?://[^)]+\)", " ", value)
    value = re.sub(r"https?://\S+", " ", value)
    value = re.sub(r"```.*?```", " ", value, flags=re.DOTALL)
    value = re.sub(r"`([^`]*)`", r"\1", value)
    value = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", value)
    value = re.sub(r"(?m)^\s*(?:[-*+]\s+|\d+[.)]\s+)", "", value)
    # Research finding labels are structural rather than spoken content.
    value = re.sub(r"\b(?:Definition|Fact|Evidence)\s*[-—–:]\s*", "", value, flags=re.I)
    # Inline source/citation markers are not part of the spoken answer.
    value = re.sub(
        r"\[(?:\^?\d+(?:\s*[,;–-]\s*\^?\d+)*|"
        r"source\s*\d+|citation\s*\d+)\]",
        "", value, flags=re.I,
    )
    value = re.sub(r"\(\s*(?:source|sources|reference|citation)\s*:\s*[^)]*\)", "", value, flags=re.I)
    value = re.sub(r"(?i)\s+(?:DOI|digital object identifier)\s*:\s*10\.\S+", "", value)
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\*\*(.*?)\*\*|__(.*?)__", lambda m: m.group(1) or m.group(2), value)
    value = re.sub(r"(?<!\w)[*_](.*?)[*_](?!\w)", r"\1", value)
    value = re.sub(r"\s+", " ", value).strip()
    if len(value) > max_chars:
        clipped = value[:max_chars]
        boundary = max(clipped.rfind(". "), clipped.rfind("? "), clipped.rfind("! "))
        if boundary > max_chars * 0.55:
            clipped = clipped[: boundary + 1]
        value = clipped.rstrip() + " The remaining details are displayed on screen."
    return value


class PiperSpeaker:
    """Synthesize speech with the Termux Piper CLI, then play 32-bit float PCM."""

    def __init__(self, config: VoiceConfig | None = None):
        self.config = config or VoiceConfig.from_environment()

    def _piper_binary(self) -> str:
        explicit = os.environ.get("JARVIS_PIPER_BIN")
        if explicit:
            found = Path(explicit).expanduser()
            if found.is_file() and os.access(found, os.X_OK):
                return str(found)
        else:
            found_on_path = shutil.which("piper")
            if found_on_path:
                return found_on_path
            for candidate in (
                Path.home() / "SEIA" / "bin" / "piper",
                Path.home() / "SEIA" / "piper",
                Path.home() / "SEIA" / "tools" / "piper",
                Path.home() / "JARVIS" / "tools" / "piper",
            ):
                if candidate.is_file() and os.access(candidate, os.X_OK):
                    return str(candidate)
        raise VoiceError(
            "The Piper Termux engine is missing. Run: bash scripts/setup_voice_termux.sh "
            "or set JARVIS_PIPER_BIN to the Piper executable."
        )

    def check_available(self) -> None:
        self._piper_binary()
        self._model_and_rate()
        if not shutil.which("play"):
            raise VoiceError("SoX audio playback is missing. Install it with: pkg install sox")

    def _model_and_rate(self) -> tuple[Path, int]:
        model = find_piper_model(self.config)
        if model is None:
            raise VoiceError(
                "The Indian-English Spicor Piper model was not found. Run: "
                "bash scripts/setup_voice_termux.sh or set JARVIS_PIPER_MODEL "
                "to the .onnx model file."
            )
        rate = 22050
        try:
            metadata = json.loads(Path(str(model) + ".json").read_text(encoding="utf-8"))
            sample_rate = metadata.get("audio", {}).get("sample_rate")
            if isinstance(sample_rate, int) and 8000 <= sample_rate <= 48000:
                rate = sample_rate
        except (OSError, ValueError, TypeError):
            pass
        return model, rate

    def speak(self, text: str) -> bool:
        spoken_text = prepare_speech_text(text)
        if not spoken_text:
            return False

        piper = self._piper_binary()
        model, sample_rate = self._model_and_rate()
        player = shutil.which("play")
        if not player:
            raise VoiceError("SoX audio playback is missing. Install it with: pkg install sox")

        environment = os.environ.copy()
        environment["PIPER_VOICE_PATH"] = str(model.parent)
        if not environment.get("ESPEAK_DATA_PATH"):
            prefix = environment.get("PREFIX", "/data/data/com.termux/files/usr")
            for candidate in (
                Path(prefix) / "share" / "espeak-ng-data",
                Path(prefix) / "share" / "espeak-data",
            ):
                if candidate.is_dir():
                    environment["ESPEAK_DATA_PATH"] = str(candidate)
                    break

        # Keep the known-working 32-bit float PCM format. Stream it to SoX
        # rather than buffering the complete synthesized answer first.
        synthesis_command = [piper, "-m", model.stem, "--output-raw", "-"]
        playback_command = [
            player, "-q", "-r", str(sample_rate), "-c", "1", "-e", "float",
            "-b", "32", "-t", "raw", "-",
        ]
        synthesis = playback = None
        try:
            synthesis = subprocess.Popen(
                synthesis_command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, env=environment,
            )
            playback = subprocess.Popen(
                playback_command, stdin=synthesis.stdout,
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            )
            synthesis.stdout.close()
            synthesis.stdin.write((spoken_text + "\n").encode("utf-8"))
            synthesis.stdin.close()
            try:
                playback_code = playback.wait(timeout=180)
                synthesis_code = synthesis.wait(timeout=120)
            except subprocess.TimeoutExpired as error:
                for process in (playback, synthesis):
                    if process.poll() is None:
                        process.kill()
                raise VoiceError("TTS timed out while generating or playing audio.") from error
            playback_error = playback.stderr.read().decode("utf-8", "replace").strip()
            synthesis_error = synthesis.stderr.read().decode("utf-8", "replace").strip()
        except (OSError, BrokenPipeError) as error:
            for process in (playback, synthesis):
                if process is not None and process.poll() is None:
                    process.kill()
            raise VoiceError(f"Piper streaming speech failed: {error}") from error
        finally:
            for process in (playback, synthesis):
                if process is not None:
                    for stream in (process.stdin, process.stdout, process.stderr):
                        if stream is not None and not stream.closed:
                            stream.close()
        if synthesis_code != 0:
            raise VoiceError(
                "Piper could not synthesize the reply."
                + (f" Details: {synthesis_error[-900:]}" if synthesis_error else "")
            )
        if playback_code != 0:
            raise VoiceError(
                "The reply was synthesized but could not be played."
                + (f" Details: {playback_error[-900:]}" if playback_error else "")
            )
        return True
