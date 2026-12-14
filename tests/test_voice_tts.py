import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from voice.config import VoiceConfig
from voice.errors import VoiceError
from voice.tts import PiperSpeaker, prepare_speech_text


class VoiceTextToSpeechTests(unittest.TestCase):
    def test_text_cleanup_removes_single_source_status_line(self):
        value = prepare_speech_text(
            "Online research answer:\nA useful answer.\n\n"
            "Source coverage: 1 source (not independently verified).\n\n"
            "Sources:\n- https://example.org"
        )
        self.assertEqual(value, "A useful answer.")

    def test_text_cleanup_removes_urls_and_markdown(self):
        value = prepare_speech_text("## Hello **JARVIS**\n- Welcome. https://example.com/page")
        self.assertIn("Hello", value)
        self.assertIn("Welcome.", value)
        self.assertNotIn("https://", value)
        self.assertNotIn("##", value)

    def test_text_cleanup_does_not_speak_source_lists_or_citations(self):
        answer = (
            "From stored research material (extractive):\n\n"
            "Photosynthesis is the process by which green plants use sunlight "
            "to make sugars from water and carbon dioxide [1].\n\n"
            "Sources:\n- Biology textbook — https://example.org/book\n"
            "- Example University (https://example.edu/page)"
        )
        spoken = prepare_speech_text(answer)
        self.assertIn("Photosynthesis is the process", spoken)
        self.assertNotIn("stored research", spoken.casefold())
        self.assertNotIn("Sources", spoken)
        self.assertNotIn("Biology textbook", spoken)
        self.assertNotIn("Example University", spoken)
        self.assertNotIn("example.org", spoken)
        self.assertNotIn("[1]", spoken)

    def test_text_cleanup_removes_research_status_metadata_but_keeps_findings(self):
        answer = (
            "Research plan: multi-source\n"
            "Planned questions: 4\n"
            "Queries attempted: 8\n"
            "Research synthesis:\n"
            "The evidence indicates that water boils at a lower temperature "
            "at high altitude.\n"
            "Evidence source: https://example.org\n"
            "Sources:\n- Example source"
        )
        spoken = prepare_speech_text(answer)
        self.assertIn("water boils at a lower temperature", spoken)
        self.assertNotIn("Research plan", spoken)
        self.assertNotIn("Queries attempted", spoken)
        self.assertNotIn("Evidence source", spoken)
        self.assertNotIn("Example source", spoken)

    def test_text_cleanup_removes_crossref_metadata_attribution(self):
        value = prepare_speech_text(
            "Scholarly record: A study of climate change. Authors: A. Researcher. "
            "Journal: Example Journal. Year: 2025. DOI: 10.1000/example. "
            "Source: Local Crossref scholarly metadata cache."
        )
        self.assertEqual(value, "")

    def test_text_cleanup_removes_local_database_attribution(self):
        value = prepare_speech_text(
            "From the local Simple English Wikipedia article 'Photosynthesis':\n\n"
            "Plants use light energy to make food.\n\n"
            "Source: Local Simple English Wikipedia database (offline)."
        )
        self.assertEqual(value, "Plants use light energy to make food.")

    def test_text_cleanup_keeps_research_findings_but_drops_report_metadata(self):
        answer = (
            "Research plan: multi-source\n"
            "Research dimensions:\n- Compare overview pages\n"
            "Research findings overview:\n"
            "Evidence candidates extracted: 19\n"
            "- Incidental claim with weak support.\n"
            "Research synthesis:\n"
            "Processed 4 documents from 6 attempted pages.\n"
            "Evidence-based findings (extractive; not independently verified):\n"
            "- Definition — Photosynthesis: green plants use light to make sugars.\n"
            "  Evidence source: https://example.org\n"
            "Research limitations:\n- Source independence is unknown.\n"
            "Sources:\n- Example University — https://example.edu"
        )
        spoken = prepare_speech_text(answer)
        self.assertIn("Photosynthesis", spoken)
        self.assertIn("green plants use light", spoken)
        self.assertNotIn("fact:", spoken.casefold())
        self.assertNotIn("appears on", spoken.casefold())
        self.assertNotIn("multi-source", spoken)
        self.assertNotIn("Compare overview", spoken)
        self.assertNotIn("Evidence candidates", spoken)
        self.assertNotIn("Processed 4 documents", spoken)
        self.assertNotIn("Evidence source", spoken)
        self.assertNotIn("Source independence", spoken)
        self.assertNotIn("Example University", spoken)

    def test_text_cleanup_removes_local_memory_and_online_answer_labels(self):
        answer = (
            "From my Stack Memory — Weekend plans:\n"
            "I have a family visit planned for Sunday.\n\n"
            "Online research answer:\n"
            "The public library is open on weekdays.\n\n"
            "Photosynthesis (local knowledge):\n"
            "Plants use light to make sugars."
        )
        spoken = prepare_speech_text(answer)
        self.assertNotIn("Stack Memory", spoken)
        self.assertNotIn("Online research answer", spoken)
        self.assertNotIn("local knowledge", spoken)
        self.assertIn("family visit planned", spoken)
        self.assertIn("public library is open", spoken)
        self.assertIn("Plants use light", spoken)

    def test_source_only_reply_is_not_spoken(self):
        self.assertEqual(
            prepare_speech_text("Sources:\n- Example title https://example.org"),
            "",
        )
        self.assertEqual(
            prepare_speech_text("Answer: 42. Sources: Encyclopedia title — https://example.org"),
            "Answer: 42.",
        )

    def test_long_text_is_capped_with_screen_notice(self):
        value = prepare_speech_text(("This is a sentence. " * 300), max_chars=500)
        self.assertLess(len(value), 600)
        self.assertIn("displayed on screen", value)

    def test_piper_streams_known_float32_pcm_to_sox(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "en_IN-spicor-medium.onnx"
            model.write_bytes(b"model")
            Path(str(model) + ".json").write_text(json.dumps({"audio": {"sample_rate": 22050}}))
            speaker = PiperSpeaker(VoiceConfig(home=Path(directory)))
            calls = []

            class FakeStream:
                def __init__(self):
                    self.closed = False
                    self.data = b""
                def write(self, value):
                    self.data += value
                def close(self):
                    self.closed = True
                def read(self):
                    return b""

            class FakeProcess:
                def __init__(self, command, **kwargs):
                    self.command = command
                    self.stdin = FakeStream() if kwargs.get("stdin") is subprocess.PIPE else None
                    self.stdout = FakeStream() if kwargs.get("stdout") is subprocess.PIPE else None
                    self.stderr = FakeStream() if kwargs.get("stderr") is subprocess.PIPE else None
                    self.returncode = 0
                    calls.append((command, kwargs, self))
                def wait(self, timeout=None):
                    return 0
                def poll(self):
                    return self.returncode
                def kill(self):
                    self.returncode = -9

            with patch("voice.tts.find_piper_model", return_value=model), \
                    patch("voice.tts.shutil.which", side_effect=["/bin/piper", "/bin/play"]), \
                    patch("voice.tts.subprocess.Popen", side_effect=FakeProcess), \
                    patch("voice.tts.Path.exists", return_value=True):
                self.assertTrue(speaker.speak("Hello from JARVIS."))

            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0][0][:4], ["/bin/piper", "-m", "en_IN-spicor-medium", "--output-raw"])
            self.assertEqual(calls[0][2].stdin.data, b"Hello from JARVIS.\n")
            self.assertEqual(calls[1][0][0], "/bin/play")
            self.assertIn("float", calls[1][0])
            self.assertIn("32", calls[1][0])

    def test_missing_piper_engine_has_setup_instruction(self):
        speaker = PiperSpeaker()
        with patch("voice.tts.shutil.which", return_value=None):
            with self.assertRaisesRegex(VoiceError, "setup_voice_termux.sh"):
                speaker.check_available()


if __name__ == "__main__":
    unittest.main()
