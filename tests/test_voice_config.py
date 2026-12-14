import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from voice.config import VoiceConfig, find_piper_model, find_vosk_model


class VoiceConfigTests(unittest.TestCase):
    def test_environment_home_and_record_limit_are_bounded(self):
        with patch.dict(os.environ, {
            "JARVIS_VOICE_HOME": "~/voice-test",
            "JARVIS_VOICE_MAX_RECORD_SECONDS": "999",
        }, clear=False):
            config = VoiceConfig.from_environment()
        self.assertEqual(config.home, Path.home() / "voice-test")
        self.assertEqual(config.max_record_seconds, 60)

    def test_invalid_record_limit_uses_safe_default(self):
        with patch.dict(os.environ, {"JARVIS_VOICE_MAX_RECORD_SECONDS": "bad"}, clear=False):
            self.assertEqual(VoiceConfig.from_environment().max_record_seconds, 15)

    def test_vosk_model_must_have_expected_acoustic_model(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "vosk"
            (model / "am").mkdir(parents=True)
            config = VoiceConfig(home=Path(directory))
            with patch.dict(os.environ, {"JARVIS_VOSK_MODEL": str(model)}, clear=False):
                self.assertIsNone(find_vosk_model(config))
                (model / "am" / "final.mdl").write_text("fixture")
                self.assertEqual(find_vosk_model(config), model)

    def test_piper_model_requires_onnx_and_json_pair(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "voice.onnx"
            model.write_bytes(b"model")
            config = VoiceConfig(home=Path(directory))
            # Isolate legacy model discovery from the developer's real home.
            # Production intentionally reuses ~/SEIA models when available.
            with patch("voice.config.Path.home", return_value=Path(directory)):
                with patch.dict(os.environ, {"JARVIS_PIPER_MODEL": str(model)}, clear=False):
                    self.assertIsNone(find_piper_model(config))
                    Path(str(model) + ".json").write_text(json.dumps({"audio": {"sample_rate": 22050}}))
                    self.assertEqual(find_piper_model(config), model)


if __name__ == "__main__":
    unittest.main()
