import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from remote.server import create_server


class RemoteServerTests(unittest.TestCase):
    def setUp(self):
        self.server = create_server(
            host="127.0.0.1",
            port=0,
            api_key="test-key",
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            daemon=True,
        )
        self.thread.start()
        host, port = self.server.server_address
        self.base = f"http://{host}:{port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, path, method="GET", data=None, headers=None):
        body = None if data is None else json.dumps(data).encode()
        req = Request(
            self.base + path,
            data=body,
            headers=headers or {},
            method=method,
        )
        try:
            with urlopen(req, timeout=3) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            with error:
                return error.code, json.loads(error.read())

    def create_session(self):
        status, data = self.request(
            "/session",
            "POST",
            headers={"X-JARVIS-Key": "test-key"},
        )
        self.assertEqual(status, 201)
        return data["session_token"]

    def test_health(self):
        status, data = self.request("/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ok")

    def test_session_requires_api_key(self):
        status, _ = self.request("/session", "POST")
        self.assertEqual(status, 401)

    def test_chat(self):
        token = self.create_session()
        session = self.server.session_manager.sessions[token]
        session["brain"].process = lambda message: (
            "test", "JARVIS: " + message
        )
        status, data = self.request(
            "/chat",
            "POST",
            {"message": "Hello"},
            {"Authorization": "Bearer " + token,
             "Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["response"], "JARVIS: Hello")

    def test_chat_requires_session(self):
        status, _ = self.request(
            "/chat",
            "POST",
            {"message": "Hello"},
            {"Authorization": "Bearer invalid",
             "Content-Type": "application/json"},
        )
        self.assertEqual(status, 401)

    def test_close_session(self):
        token = self.create_session()
        status, data = self.request(
            "/session",
            "DELETE",
            headers={"Authorization": "Bearer " + token},
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["closed"])


    def test_unicode_api_key_is_compared_as_utf8_without_crashing(self):
        self.server.api_key = "sëcret-key"
        status, data = self.request(
            "/session",
            "POST",
            headers={"X-JARVIS-Key": "sëcret-key"},
        )
        self.assertEqual(status, 201)
        self.assertIn("session_token", data)

    def test_chat_processing_exception_returns_generic_500(self):
        token = self.create_session()
        session = self.server.session_manager.sessions[token]

        def fail(_message):
            raise RuntimeError("internal details must not leak")

        session["brain"].process = fail
        status, data = self.request(
            "/chat",
            "POST",
            {"message": "trigger error"},
            {"Authorization": "Bearer " + token,
             "Content-Type": "application/json"},
        )
        self.assertEqual(status, 500)
        self.assertEqual(data["error"], "JARVIS could not process the message.")
        self.assertNotIn("internal details", str(data))


if __name__ == "__main__":
    unittest.main()
