import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from voice.config import VoiceConfig
from voice.errors import VoiceError
from voice.stt import TermuxMicrophone, VoskRecognizer, _import_vosk_runtime


class VoiceSpeechToTextTests(unittest.TestCase):
    def test_termux_vosk_runtime_is_used_when_upstream_module_is_missing(self):
        fake_runtime = SimpleNamespace(Model=object, KaldiRecognizer=object, SetLogLevel=lambda level: None)
        with patch.dict(sys.modules, {"vosk": None, "vosk_termux": fake_runtime}):
            self.assertIs(_import_vosk_runtime(), fake_runtime)

    def test_upstream_vosk_runtime_is_preferred_when_available(self):
        upstream = SimpleNamespace(Model=object, KaldiRecognizer=object, SetLogLevel=lambda level: None)
        termux = SimpleNamespace(Model=object, KaldiRecognizer=object, SetLogLevel=lambda level: None)
        with patch.dict(sys.modules, {"vosk": upstream, "vosk_termux": termux}):
            self.assertIs(_import_vosk_runtime(), upstream)
    def test_microphone_requires_termux_api_and_ffmpeg(self):
        recorder = TermuxMicrophone()
        with patch("voice.stt.shutil.which", side_effect=[None]):
            with self.assertRaisesRegex(VoiceError, "Termux:API"):
                recorder.check_available()

    def test_record_wav_starts_stops_and_converts(self):
        with tempfile.TemporaryDirectory() as directory:
            config = VoiceConfig(home=Path(directory), max_record_seconds=5)
            microphone = TermuxMicrophone(config)

            def fake_run(command, **kwargs):
                if command[0] == "/bin/recorder" and "-f" in command:
                    Path(command[command.index("-f") + 1]).write_bytes(b"a" * 2048)
                elif command[0] == "/bin/ffmpeg":
                    Path(command[-1]).write_bytes(b"wav-fixture")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with patch("voice.stt.shutil.which", side_effect=["/bin/recorder", "/bin/ffmpeg"]), \
                    patch("voice.stt.subprocess.run", side_effect=fake_run) as run:
                wav_path = microphone.record_wav(input_fn=lambda prompt: "")

            self.assertTrue(wav_path.is_file())
            self.assertEqual(wav_path.suffix, ".wav")
            self.assertEqual(run.call_count, 3)
            self.assertEqual(run.call_args_list[0].args[0][0], "/bin/recorder")
            self.assertEqual(run.call_args_list[1].args[0], ["/bin/recorder", "-q"])
            wav_path.unlink()

    def test_recording_failure_is_explained(self):
        with tempfile.TemporaryDirectory() as directory:
            microphone = TermuxMicrophone(VoiceConfig(home=Path(directory)))
            with patch("voice.stt.shutil.which", side_effect=["/bin/recorder", "/bin/ffmpeg"]), \
                    patch("voice.stt.subprocess.run", return_value=SimpleNamespace(
                        returncode=1, stdout="", stderr="permission denied"
                    )):
                with self.assertRaisesRegex(VoiceError, "microphone recording could not start"):
                    microphone.record_wav()

    def test_vosk_transcribes_pcm_wav(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wav_path = root / "sample.wav"
            with wave.open(str(wav_path), "wb") as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(16000)
                audio.writeframes(b"\0\0" * 8000)
            model_dir = root / "model"
            (model_dir / "am").mkdir(parents=True)
            (model_dir / "am" / "final.mdl").write_text("fixture")

            class FakeRecognizer:
                def __init__(self, model, sample_rate):
                    self.sample_rate = sample_rate
                def SetWords(self, enabled):
                    self.words = enabled
                def AcceptWaveform(self, frames):
                    return True
                def FinalResult(self):
                    return json.dumps({"text": "what is photosynthesis"})

            fake_vosk = SimpleNamespace(
                Model=lambda path: object(),
                SetLogLevel=lambda level: None,
                KaldiRecognizer=FakeRecognizer,
            )
            recognizer = VoskRecognizer(VoiceConfig(home=root))
            with patch("voice.stt.find_vosk_model", return_value=model_dir), \
                    patch.dict(sys.modules, {"vosk": fake_vosk}):
                self.assertEqual(recognizer.transcribe_wav(wav_path), "what is photosynthesis")

    def test_non_mono_or_non_pcm_wav_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "stereo.wav"
            with wave.open(str(wav_path), "wb") as audio:
                audio.setnchannels(2)
                audio.setsampwidth(2)
                audio.setframerate(16000)
                audio.writeframes(b"\0\0\0\0" * 100)
            recognizer = VoskRecognizer(VoiceConfig(home=Path(directory)), model=object())
            with self.assertRaisesRegex(VoiceError, "mono, 16-bit PCM"):
                recognizer.transcribe_wav(wav_path)


if __name__ == "__main__":
    unittest.main()
