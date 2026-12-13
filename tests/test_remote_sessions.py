import unittest
from unittest.mock import patch

from remote.sessions import SessionManager


class RemoteSessionTests(unittest.TestCase):
    def setUp(self):
        self.manager = SessionManager(max_sessions=2, timeout=30)

    @patch("remote.sessions.JARVISBrain")
    def test_sessions_are_independent(self, brain):
        brain.side_effect = [object(), object()]
        first = self.manager.create_session()
        second = self.manager.create_session()
        self.assertNotEqual(first, second)
        self.assertIsNot(
            self.manager.get_brain(first),
            self.manager.get_brain(second),
        )

    @patch("remote.sessions.JARVISBrain")
    def test_session_limit(self, brain):
        self.manager.create_session()
        self.manager.create_session()
        with self.assertRaises(RuntimeError):
            self.manager.create_session()

    @patch("remote.sessions.JARVISBrain")
    def test_close_session(self, brain):
        token = self.manager.create_session()
        self.assertTrue(self.manager.close_session(token))
        self.assertIsNone(self.manager.get_brain(token))

    def test_invalid_token(self):
        self.assertIsNone(self.manager.get_brain(None))
        self.assertIsNone(self.manager.get_brain("invalid"))

    @patch("remote.sessions.JARVISBrain")
    @patch("remote.sessions.time.monotonic")
    def test_expired_session(self, clock, brain):
        clock.return_value = 100
        token = self.manager.create_session()
        clock.return_value = 131
        self.assertIsNone(self.manager.get_brain(token))
        self.assertEqual(self.manager.session_count(), 0)


if __name__ == "__main__":
    unittest.main()
