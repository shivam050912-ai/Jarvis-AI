from io import StringIO
from unittest.mock import Mock, patch
import unittest

import main


class MainCliTests(unittest.TestCase):
    def test_provisional_single_provider_answer_is_not_printed_twice(self):
        class FakeBrain:
            def __init__(self, progress_callback=None):
                self.progress_callback = progress_callback
                self.last_provisional_answer = None
                self.memory = Mock()
                self.memory.count.return_value = 0

            def process(self, text):
                self.last_provisional_answer = None
                if text == "question":
                    answer = "Online research answer: A provisional fact."
                    self.last_provisional_answer = answer
                    self.progress_callback(
                        "__JARVIS_PROVISIONAL_ANSWER__\n" + answer
                    )
                    return "question", answer
                return "exit", "Goodbye."

        output = StringIO()
        with patch.object(main, "JARVISBrain", FakeBrain), \
                patch("builtins.input", side_effect=["question", "exit"]), \
                patch("sys.stdout", output):
            main.main()

        rendered = output.getvalue()
        self.assertEqual(rendered.count("A provisional fact."), 1)
        self.assertIn("Goodbye.", rendered)

    def test_voice_command_enters_and_returns_from_voice_mode(self):
        class FakeBrain:
            def __init__(self, progress_callback=None):
                self.last_provisional_answer = None
                self.memory = Mock()
                self.memory.count.return_value = 0

            def process(self, text):
                return "exit", "Goodbye."

        voice = Mock()
        voice.run.return_value = False
        output = StringIO()
        with patch.object(main, "JARVISBrain", FakeBrain), \
                patch("voice.VoiceAssistant", return_value=voice), \
                patch("builtins.input", side_effect=["voice", "exit"]), \
                patch("sys.stdout", output):
            main.main()

        voice.run.assert_called_once()
        self.assertIn("push-to-talk mode", output.getvalue())


if __name__ == "__main__":
    unittest.main()
