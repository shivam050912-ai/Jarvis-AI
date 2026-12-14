import ipaddress
import socket
import ssl
import http.client
from dataclasses import dataclass
from urllib.parse import urlsplit

from config.settings import VERSION
from tools.search.quality import SearchQuality


@dataclass(frozen=True)
class PinnedResponse:
    status: int
    headers: object
    body: bytes
    url: str


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, port, connect_ip, timeout):
        super().__init__(host, port, timeout=timeout)
        self.connect_ip = connect_ip

    def connect(self):
        self.sock = socket.create_connection(
            (self.connect_ip, self.port), self.timeout
        )


class _PinnedHTTPSConnection(_PinnedHTTPConnection):
    def connect(self):
        raw = socket.create_connection(
            (self.connect_ip, self.port), self.timeout
        )
        try:
            context = ssl.create_default_context()
            self.sock = context.wrap_socket(
                raw, server_hostname=self.host
            )
        except BaseException:
            raw.close()
            raise


class PinnedHTTPTransport:
    def __init__(self):
        self.quality = SearchQuality()

    def _resolve(self, host, port):
        try:
            records = socket.getaddrinfo(
                host, port, type=socket.SOCK_STREAM
            )
        except OSError as exc:
            raise ValueError("Could not resolve destination host") from exc

        addresses = list(dict.fromkeys(item[4][0] for item in records))
        if not addresses:
            raise ValueError("Destination has no IP addresses")

        for address in addresses:
            if "%" in address:
                raise ValueError("Scoped IP addresses are not allowed")

            ip = ipaddress.ip_address(address)

            if ip.version == 6 and ip.ipv4_mapped is not None:
                ip = ip.ipv4_mapped

            if not ip.is_global:
                raise ValueError("Destination resolves to a non-public IP")

        return addresses

    def fetch(self, url, timeout=15, max_bytes=2_000_000, headers=None):
        if timeout <= 0 or max_bytes <= 0:
            raise ValueError("Timeout and maximum size must be positive")
        if headers is None:
            headers = {}
        if not isinstance(headers, dict):
            raise TypeError("Request headers must be a dictionary")
        allowed_conditional = {"if-none-match", "if-modified-since"}
        safe_headers = {}
        for name, value in headers.items():
            key = str(name).strip().casefold()
            text = str(value).strip()
            if key not in allowed_conditional or not text or "\r" in text or "\n" in text:
                raise ValueError("Only safe conditional HTTP headers are supported")
            safe_headers[key.title() if key == "if-none-match" else "If-Modified-Since"] = text

        if not self.quality.validate_url(url):
            raise ValueError("Invalid or unsupported URL")

        parsed = urlsplit(url)
        original_host = parsed.hostname
        port = parsed.port or (443 if parsed.scheme == "https" else 80)

        try:
            host = original_host.encode("idna").decode("ascii")
        except UnicodeError as exc:
            raise ValueError("Invalid destination hostname") from exc

        addresses = self._resolve(host, port)
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query

        host_header = f"[{host}]" if ":" in host else host
        if port != (443 if parsed.scheme == "https" else 80):
            host_header += f":{port}"

        last_error = None

        for address in addresses:
            connection = None
            try:
                connection_class = (
                    _PinnedHTTPSConnection
                    if parsed.scheme == "https"
                    else _PinnedHTTPConnection
                )
                connection = connection_class(
                    host, port, address, timeout
                )
                connection.request(
                    "GET",
                    path,
                    headers={
                        "Host": host_header,
                        "User-Agent": f"JARVIS/{VERSION} research assistant",
                        "Accept": "text/html,application/xhtml+xml",
                        "Connection": "close",
                        **safe_headers,
                    },
                )
                response = connection.getresponse()

                length = response.getheader("Content-Length")
                if length:
                    try:
                        if int(length) > max_bytes:
                            raise ValueError(
                                "Webpage exceeds maximum size"
                            )
                    except ValueError as exc:
                        if str(exc) == "Webpage exceeds maximum size":
                            raise
                        raise ValueError(
                            "Invalid Content-Length header"
                        ) from exc

                body = response.read(max_bytes + 1)
                if len(body) > max_bytes:
                    raise ValueError("Webpage exceeds maximum size")

                return PinnedResponse(
                    status=response.status,
                    headers=response.headers,
                    body=body,
                    url=url,
                )
            except ValueError:
                raise
            except (OSError, ssl.SSLError, http.client.HTTPException) as exc:
                last_error = exc
            finally:
                if connection is not None:
                    connection.close()

        raise ConnectionError(
            "Could not connect to any validated destination IP"
        ) from last_error
