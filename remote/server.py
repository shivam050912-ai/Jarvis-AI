import hmac
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from remote.sessions import SessionManager


class RemoteHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class RemoteAPIHandler(BaseHTTPRequestHandler):
    MAX_BODY = 16384
    MAX_MESSAGE = 4000

    def _send(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > self.MAX_BODY:
            raise ValueError("Invalid request size.")

        if "application/json" not in self.headers.get("Content-Type", ""):
            raise ValueError("Content-Type must be application/json.")

        data = json.loads(self.rfile.read(length))
        if not isinstance(data, dict):
            raise ValueError("JSON object required.")
        return data

    def _session_token(self):
        value = self.headers.get("Authorization", "")
        scheme, separator, token = value.partition(" ")
        if scheme.lower() != "bearer" or not separator or not token:
            return None
        return token

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok"})
        else:
            self._send(404, {"error": "Not found."})

    def do_POST(self):
        if self.path == "/session":
            supplied = self.headers.get("X-JARVIS-Key", "")
            if not hmac.compare_digest(
                supplied.encode("utf-8"), self.server.api_key.encode("utf-8")
            ):
                self._send(401, {"error": "Unauthorized."})
                return

            try:
                token = self.server.session_manager.create_session()
            except RuntimeError:
                self._send(503, {"error": "Session limit reached."})
                return

            self._send(201, {"session_token": token})
            return

        if self.path == "/chat":
            token = self._session_token()
            if token is None:
                self._send(401, {"error": "Session token required."})
                return

            try:
                data = self._read_json()
                message = data.get("message")
                if not isinstance(message, str) or not message.strip():
                    raise ValueError("A non-empty message is required.")
                if len(message) > self.MAX_MESSAGE:
                    raise ValueError("Message is too long.")
            except (ValueError, TypeError, json.JSONDecodeError):
                self._send(400, {"error": "Invalid message request."})
                return

            try:
                result = self.server.session_manager.process_text(
                    token, message
                )
            except Exception:
                self._send(500, {
                    "error": "JARVIS could not process the message."
                })
                return
            if result is None:
                self._send(401, {"error": "Invalid or expired session."})
                return

            intent, response = result
            self._send(200, {"intent": intent, "response": response})
            return

        self._send(404, {"error": "Not found."})

    def do_DELETE(self):
        if self.path != "/session":
            self._send(404, {"error": "Not found."})
            return

        token = self._session_token()
        if token is None:
            self._send(401, {"error": "Session token required."})
            return

        if not self.server.session_manager.close_session(token):
            self._send(401, {"error": "Invalid session."})
            return

        self._send(200, {"closed": True})

    def log_message(self, format, *args):
        return


def create_server(
    host="127.0.0.1",
    port=8765,
    session_manager=None,
    api_key=None,
):
    if not isinstance(api_key, str) or not api_key:
        raise ValueError("A remote API key is required.")

    manager = session_manager or SessionManager()
    server = RemoteHTTPServer((host, port), RemoteAPIHandler)
    server.session_manager = manager
    server.api_key = api_key
    return server
