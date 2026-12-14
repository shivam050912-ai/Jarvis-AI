import unittest
from unittest.mock import Mock

from core.conversation import Conversation


class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.conversation = Conversation()
        self.memory = Mock()

    def test_basic_greeting(self):
        answer = self.conversation.respond("greeting", "hello", self.memory)
        self.assertEqual(answer, "Hello! JARVIS is online. What shall we work on?")

    def test_time_specific_greeting(self):
        answer = self.conversation.respond("greeting", "good evening", self.memory)
        self.assertEqual(answer, "Good Evening! JARVIS is online. What shall we work on?")

    def test_good_night_greeting(self):
        answer = self.conversation.respond("greeting", "good night", self.memory)
        self.assertEqual(answer, "Good Night! JARVIS is online. What shall we work on?")

    def test_acknowledgement(self):
        answer = self.conversation.respond("acknowledgement", None, self.memory)
        self.assertIn("Got it", answer)

    def test_ok_meaning(self):
        answer = self.conversation.respond("ok_meaning", None, self.memory)
        self.assertIn("oll korrect", answer)

    def test_casual_conversation(self):
        answer = self.conversation.respond("casual", None, self.memory)
        self.assertEqual(answer, "I'm here and ready to help. What's on your mind?")

    def test_positive_feedback(self):
        answer = self.conversation.respond("positive_feedback", None, self.memory)
        self.assertEqual(answer, "Thank you! I'm glad I could help.")


if __name__ == "__main__":
    unittest.main()
