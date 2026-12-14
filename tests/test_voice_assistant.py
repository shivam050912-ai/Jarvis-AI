import unittest
from unittest.mock import Mock

from voice.assistant import VoiceAssistant
from voice.errors import VoiceError


class VoiceAssistantTests(unittest.TestCase):
    def test_voice_session_transcribes_processes_and_speaks(self):
        recognizer = Mock()
        recognizer.listen.return_value = "hello jarvis"
        recognizer.check_available.return_value = None
        speaker = Mock()
        speaker.check_available.return_value = None
        brain = Mock()
        brain.process.return_value = ("greeting", "Hello. How can I help?")
        assistant = VoiceAssistant(recognizer=recognizer, speaker=speaker)
        inputs = iter(["", "text"])

        with unittest.mock.patch("builtins.print"), \
                unittest.mock.patch("voice.assistant.TermuxMicrophone"):
            self.assertFalse(assistant.run(brain, input_fn=lambda prompt: next(inputs)))
        recognizer.listen.assert_called_once()
        brain.process.assert_called_once_with("hello jarvis")
        speaker.speak.assert_called_once_with("Hello. How can I help?")

    def test_voice_exit_command_closes_application(self):
        recognizer = Mock()
        recognizer.check_available.return_value = None
        speaker = Mock()
        speaker.check_available.return_value = None
        brain = Mock()
        brain.process.return_value = ("exit", "Goodbye.")
        assistant = VoiceAssistant(recognizer=recognizer, speaker=speaker)
        with unittest.mock.patch("builtins.print"), \
                unittest.mock.patch("voice.assistant.TermuxMicrophone"):
            self.assertTrue(assistant.run(brain, input_fn=lambda prompt: "exit"))
        brain.process.assert_called_once_with("exit")
        speaker.speak.assert_called_once_with("Goodbye.")

    def test_setup_error_returns_to_text_mode_without_crashing(self):
        recognizer = Mock()
        recognizer.check_available.side_effect = VoiceError("missing Vosk")
        speaker = Mock()
        assistant = VoiceAssistant(recognizer=recognizer, speaker=speaker)
        with unittest.mock.patch("builtins.print"), \
                unittest.mock.patch("voice.assistant.TermuxMicrophone"):
            self.assertFalse(assistant.run(Mock()))
        speaker.check_available.assert_not_called()


if __name__ == "__main__":
    unittest.main()
