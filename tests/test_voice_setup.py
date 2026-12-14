import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from voice.setup_models import install_spicor, install_vosk


class VoiceSetupTests(unittest.TestCase):
    def test_reuses_an_existing_vosk_model_without_downloading(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("voice.setup_models.find_vosk_model", return_value=Path("/legacy/vosk")), \
                    patch("voice.setup_models.download") as download:
                install_vosk(Path(directory) / "models")
            download.assert_not_called()

    def test_reuses_an_existing_piper_model_without_downloading(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("voice.setup_models.find_piper_model", return_value=Path("/legacy/spicor.onnx")), \
                    patch("voice.setup_models.download") as download:
                install_spicor(Path(directory) / "models")
            download.assert_not_called()


if __name__ == "__main__":
    unittest.main()
