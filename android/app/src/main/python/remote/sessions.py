import secrets
import threading
import time

from config.settings import DB_PATH
from core.brain import JARVISBrain


class SessionManager:
    def __init__(
        self,
        db_path=DB_PATH,
        max_sessions=10,
        timeout=1800,
    ):
        if max_sessions < 1 or timeout <= 0:
            raise ValueError("Invalid session limits.")

        self.db_path = db_path
        self.max_sessions = max_sessions
        self.timeout = timeout
        self.sessions = {}
        self.lock = threading.RLock()

    def _remove_expired(self):
        now = time.monotonic()
        expired = [
            token for token, session in self.sessions.items()
            if now - session["last_activity"] >= self.timeout
        ]

        for token in expired:
            del self.sessions[token]

    def create_session(self):
        with self.lock:
            self._remove_expired()

            if len(self.sessions) >= self.max_sessions:
                raise RuntimeError("Maximum sessions reached.")

            token = secrets.token_urlsafe(32)

            self.sessions[token] = {
                "brain": JARVISBrain(db_path=self.db_path),
                "last_activity": time.monotonic(),
                "request_lock": threading.RLock(),
            }

            return token

    def get_brain(self, token):
        if not isinstance(token, str) or not token:
            return None

        with self.lock:
            self._remove_expired()
            session = self.sessions.get(token)

            if session is None:
                return None

            session["last_activity"] = time.monotonic()
            return session["brain"]

    def process_text(self, token, text):
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Message cannot be empty.")

        with self.lock:
            self._remove_expired()
            session = self.sessions.get(token)
            if session is None:
                return None
            session["last_activity"] = time.monotonic()

        with session["request_lock"]:
            return session["brain"].process(text)

    def close_session(self, token):
        with self.lock:
            return self.sessions.pop(token, None) is not None

    def session_count(self):
        with self.lock:
            self._remove_expired()
            return len(self.sessions)
