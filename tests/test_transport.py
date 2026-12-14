import unittest
from unittest.mock import Mock, patch

from tools.search.transport import (
    PinnedHTTPTransport,
    _PinnedHTTPConnection,
    _PinnedHTTPSConnection,
)


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.transport = PinnedHTTPTransport()

    def dns(self, *addresses):
        return [
            (2, 1, 6, "", (address, 443))
            for address in addresses
        ]

    @patch("tools.search.transport.socket.getaddrinfo")
    def test_accepts_public_dns(self, resolve):
        resolve.return_value = self.dns("93.184.216.34")
        result = self.transport._resolve("example.com", 443)
        self.assertEqual(result, ["93.184.216.34"])

    @patch("tools.search.transport.socket.getaddrinfo")
    def test_rejects_private_dns(self, resolve):
        resolve.return_value = self.dns("127.0.0.1")
        with self.assertRaises(ValueError):
            self.transport._resolve("example.com", 443)

    @patch("tools.search.transport.socket.getaddrinfo")
    def test_rejects_mixed_public_private_dns(self, resolve):
        resolve.return_value = self.dns(
            "93.184.216.34", "10.0.0.1"
        )
        with self.assertRaises(ValueError):
            self.transport._resolve("example.com", 443)

    @patch("tools.search.transport.socket.getaddrinfo")
    def test_rejects_scoped_ipv6(self, resolve):
        resolve.return_value = self.dns("fe80::1%eth0")
        with self.assertRaises(ValueError):
            self.transport._resolve("example.com", 443)

    @patch("tools.search.transport.socket.getaddrinfo")
    def test_rejects_private_ipv4_mapped_ipv6(self, resolve):
        resolve.return_value = self.dns("::ffff:127.0.0.1")
        with self.assertRaises(ValueError):
            self.transport._resolve("example.com", 443)

    @patch("tools.search.transport.socket.create_connection")
    def test_http_connects_to_pinned_ip(self, create):
        connection = _PinnedHTTPConnection(
            "example.com", 80, "93.184.216.34", 5
        )
        fake_socket = Mock()
        create.return_value = fake_socket
        connection.connect()
        create.assert_called_once_with(
            ("93.184.216.34", 80), 5
        )
        self.assertIs(connection.sock, fake_socket)
        connection.close()

    @patch("tools.search.transport.ssl.create_default_context")
    @patch("tools.search.transport.socket.create_connection")
    def test_https_preserves_hostname_verification(
        self, create, context_factory
    ):
        raw = Mock()
        wrapped = Mock()
        create.return_value = raw
        context = Mock()
        context.wrap_socket.return_value = wrapped
        context_factory.return_value = context

        connection = _PinnedHTTPSConnection(
            "example.com", 443, "93.184.216.34", 5
        )
        connection.connect()

        create.assert_called_once_with(
            ("93.184.216.34", 443), 5
        )
        context.wrap_socket.assert_called_once_with(
            raw, server_hostname="example.com"
        )
        self.assertIs(connection.sock, wrapped)
        connection.close()

    def make_response(self, length="3", body=b"abc"):
        response = Mock()
        response.status = 200
        response.headers = {}
        response.getheader.return_value = length
        response.read.return_value = body
        return response

    @patch("tools.search.transport.socket.getaddrinfo")
    @patch("tools.search.transport._PinnedHTTPConnection")
    def test_fetch_uses_resolved_ip_and_closes(
        self, connection_class, resolve
    ):
        resolve.return_value = self.dns("93.184.216.34")
        connection = connection_class.return_value
        connection.getresponse.return_value = self.make_response()

        result = self.transport.fetch("http://example.com/page")

        self.assertEqual(result.status, 200)
        self.assertEqual(result.body, b"abc")
        connection_class.assert_called_once_with(
            "example.com", 80, "93.184.216.34", 15
        )
        connection.close.assert_called_once()

    @patch("tools.search.transport.socket.getaddrinfo")
    @patch("tools.search.transport._PinnedHTTPConnection")
    def test_fetch_sends_only_conditional_headers(self, connection_class, resolve):
        resolve.return_value = self.dns("93.184.216.34")
        connection = connection_class.return_value
        connection.getresponse.return_value = self.make_response()
        self.transport.fetch(
            "http://example.com/page",
            headers={"If-None-Match": '"v1"'},
        )
        request_headers = connection.request.call_args.kwargs["headers"]
        self.assertEqual(request_headers["If-None-Match"], '"v1"')

    def test_rejects_unsafe_conditional_header(self):
        with self.assertRaises(ValueError):
            self.transport.fetch(
                "http://example.com/page",
                headers={"Authorization": "secret"},
            )
        with self.assertRaises(ValueError):
            self.transport.fetch(
                "http://example.com/page",
                headers={"If-None-Match": "bad\r\nInjected: yes"},
            )

    @patch("tools.search.transport.socket.getaddrinfo")
    @patch("tools.search.transport._PinnedHTTPConnection")
    def test_rejects_oversized_content_length(
        self, connection_class, resolve
    ):
        resolve.return_value = self.dns("93.184.216.34")
        connection = connection_class.return_value
        connection.getresponse.return_value = self.make_response(
            length="100"
        )

        with self.assertRaises(ValueError):
            self.transport.fetch(
                "http://example.com", max_bytes=10
            )
        connection.close.assert_called_once()

    @patch("tools.search.transport.socket.getaddrinfo")
    @patch("tools.search.transport._PinnedHTTPConnection")
    def test_rejects_invalid_content_length(
        self, connection_class, resolve
    ):
        resolve.return_value = self.dns("93.184.216.34")
        connection = connection_class.return_value
        connection.getresponse.return_value = self.make_response(
            length="invalid"
        )

        with self.assertRaises(ValueError):
            self.transport.fetch("http://example.com")
        connection.close.assert_called_once()

    @patch("tools.search.transport.socket.getaddrinfo")
    @patch("tools.search.transport._PinnedHTTPConnection")
    def test_rejects_oversized_body_without_length(
        self, connection_class, resolve
    ):
        resolve.return_value = self.dns("93.184.216.34")
        connection = connection_class.return_value
        connection.getresponse.return_value = self.make_response(
            length=None, body=b"x" * 11
        )

        with self.assertRaises(ValueError):
            self.transport.fetch(
                "http://example.com", max_bytes=10
            )
        connection.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
