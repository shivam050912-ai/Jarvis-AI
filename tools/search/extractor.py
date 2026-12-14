from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit

from tools.search.transport import PinnedHTTPTransport


@dataclass(frozen=True)
class ExtractedBlock:
    kind: str
    text: str
    level: int = 0


@dataclass(frozen=True)
class NotModifiedResult:
    url: str
    etag: str = ""
    http_last_modified: str = ""
    fetched_at: str = ""
    not_modified: bool = True


@dataclass(frozen=True)
class ExtractionResult:
    url: str
    title: str
    description: str
    text: str
    content_type: str
    canonical_url: str = ""
    blocks: tuple = ()
    links: tuple = ()
    author: str = ""
    published_at: str = ""
    modified_at: str = ""
    language: str = ""
    fetched_at: str = ""
    etag: str = ""
    http_last_modified: str = ""


class _PageParser(HTMLParser):
    SKIP_TAGS = {
        "script", "style", "noscript", "svg", "nav",
        "header", "footer", "aside", "form"
    }
    BLOCK_TAGS = {
        "p", "div", "section", "article", "main",
        "h1", "h2", "h3", "h4", "li", "br"
    }

    VOID_TAGS = {
        "area", "base", "br", "col", "embed", "hr",
        "img", "input", "link", "meta", "param",
        "source", "track", "wbr"
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = []
        self.description = ""
        self.canonical = ""
        self.author = ""
        self.published_at = ""
        self.modified_at = ""
        self.language = ""
        self.links = []
        self.text = []
        self.skip_stack = []
        self.in_title = False
        self.in_head = False
        self.blocks = []
        self.active_block_tag = None
        self.active_block_kind = None
        self.active_block_level = 0
        self.active_block_parts = []

    def finish_block(self):
        if self.active_block_tag is None:
            return
        value = " ".join(" ".join(self.active_block_parts).split())
        if value:
            self.blocks.append(ExtractedBlock(
                self.active_block_kind,
                value,
                self.active_block_level,
            ))
        self.active_block_tag = None
        self.active_block_kind = None
        self.active_block_level = 0
        self.active_block_parts = []

    def start_block(self, tag, kind, level=0):
        self.finish_block()
        self.active_block_tag = tag
        self.active_block_kind = kind
        self.active_block_level = level
        self.active_block_parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if self.skip_stack:
            if tag not in self.VOID_TAGS:
                self.skip_stack.append(tag)
            return

        if tag in self.SKIP_TAGS:
            self.skip_stack.append(tag)
            return

        if tag == "html":
            self.language = attrs.get("lang", "").strip()

        if tag == "head":
            self.in_head = True
            return

        if tag == "title":
            self.in_title = True
            return

        if tag == "meta":
            name = attrs.get("name", "").strip().casefold()
            prop = attrs.get("property", "").strip().casefold()
            key = prop or name
            content = attrs.get("content", "").strip()
            if name == "description":
                self.description = content
            elif key in {"author", "article:author", "parsely-author"} and content:
                self.author = content
            elif key in {"article:published_time", "datepublished", "date"} and content:
                self.published_at = content
            elif key in {"article:modified_time", "datemodified", "last-modified"} and content:
                self.modified_at = content

        if tag == "link":
            if "canonical" in attrs.get("rel", "").lower().split():
                self.canonical = attrs.get("href", "").strip()

        if tag == "a":
            href = attrs.get("href", "").strip()
            if href and not href.casefold().startswith(("javascript:", "mailto:", "tel:", "data:")):
                self.links.append(href)

        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.start_block(tag, "heading", int(tag[1]))
        elif tag == "li":
            self.start_block(tag, "list_item")
        elif tag == "tr":
            self.start_block(tag, "table_row")
        elif tag == "p" and self.active_block_tag != "li":
            self.start_block(tag, "paragraph")

        if tag in self.BLOCK_TAGS:
            self.text.append(" ")

    def handle_endtag(self, tag):
        if self.skip_stack:
            if tag in self.skip_stack:
                index = len(self.skip_stack) - 1 - self.skip_stack[::-1].index(tag)
                del self.skip_stack[index:]
            return

        if tag == self.active_block_tag:
            self.finish_block()

        if tag == "head":
            self.in_head = False
        elif tag == "title":
            self.in_title = False

        if tag in self.BLOCK_TAGS:
            self.text.append(" ")

    def handle_data(self, data):
        if self.skip_stack:
            return

        if self.in_title:
            self.title.append(data)
            return

        if self.in_head:
            return

        self.text.append(data)
        if self.active_block_tag is not None:
            self.active_block_parts.append(data)


class WebPageExtractor:
    REDIRECT_CODES = {301, 302, 303, 307, 308}

    def __init__(
        self,
        timeout=15,
        max_bytes=2_000_000,
        max_chars=100_000,
        max_redirects=5,
        transport=None,
    ):
        if timeout <= 0 or max_bytes <= 0 or max_chars <= 0:
            raise ValueError("Limits and timeout must be positive")
        if max_redirects < 0:
            raise ValueError("max_redirects cannot be negative")

        self.timeout = timeout
        self.max_bytes = max_bytes
        self.max_chars = max_chars
        self.max_redirects = max_redirects
        self.transport = transport or PinnedHTTPTransport()

    def extract(self, url, timeout=None, max_bytes=None, same_host=False, conditional_headers=None):
        active_timeout = self.timeout if timeout is None else timeout
        active_max_bytes = self.max_bytes if max_bytes is None else max_bytes
        if not isinstance(active_timeout, (int, float)) or isinstance(active_timeout, bool) or active_timeout <= 0:
            raise ValueError("Timeout must be a positive number")
        if not isinstance(active_max_bytes, int) or isinstance(active_max_bytes, bool) or active_max_bytes < 1:
            raise ValueError("Maximum response size must be a positive integer")
        if not isinstance(same_host, bool):
            raise TypeError("same_host must be boolean")
        initial_host = (urlsplit(url).hostname or "").casefold()
        current_url = url

        for redirect_count in range(self.max_redirects + 1):
            fetch_kwargs = {
                "timeout": active_timeout,
                "max_bytes": active_max_bytes,
            }
            if conditional_headers:
                fetch_kwargs["headers"] = conditional_headers
            response = self.transport.fetch(current_url, **fetch_kwargs)

            if response.status == 304:
                return NotModifiedResult(
                    url=current_url,
                    etag=response.headers.get("ETag", ""),
                    http_last_modified=response.headers.get("Last-Modified", ""),
                    fetched_at=__import__("datetime").datetime.now(
                        __import__("datetime").timezone.utc
                    ).isoformat(),
                )

            if response.status in self.REDIRECT_CODES:
                location = response.headers.get("Location")
                if not location:
                    raise ValueError("Redirect has no destination")
                if redirect_count >= self.max_redirects:
                    raise ValueError("Too many redirects")
                next_url = urljoin(current_url, location)
                if same_host and (urlsplit(next_url).hostname or "").casefold() != initial_host:
                    raise ValueError("Redirect left the permitted host")
                current_url = next_url
                continue

            if response.status < 200 or response.status >= 300:
                raise HTTPError(
                    current_url,
                    response.status,
                    "HTTP error",
                    response.headers,
                    None,
                )

            content_type_header = response.headers.get(
                "Content-Type", ""
            )
            content_type = (
                content_type_header.split(";")[0].strip().lower()
            )

            if content_type not in ("text/html", "application/xhtml+xml"):
                raise ValueError("URL does not contain an HTML webpage")

            charset = "utf-8"
            if hasattr(response.headers, "get_content_charset"):
                charset = (
                    response.headers.get_content_charset() or "utf-8"
                )
            else:
                for part in content_type_header.split(";")[1:]:
                    key, separator, value = part.strip().partition("=")
                    if separator and key.lower() == "charset":
                        charset = value.strip("\"'")
                        break

            try:
                html = response.body.decode(charset, errors="replace")
            except LookupError:
                html = response.body.decode("utf-8", errors="replace")

            parser = _PageParser()
            parser.feed(html)
            parser.close()
            parser.finish_block()

            title = " ".join(" ".join(parser.title).split())
            text = " ".join(" ".join(parser.text).split())

            return ExtractionResult(
                url=current_url,
                title=title,
                description=parser.description,
                text=text[:self.max_chars],
                content_type=content_type,
                canonical_url=(
                    urljoin(current_url, parser.canonical)
                    if parser.canonical else current_url
                ),
                blocks=tuple(parser.blocks),
                links=tuple(dict.fromkeys(
                    urljoin(current_url, value) for value in parser.links
                )),
                author=parser.author,
                published_at=parser.published_at,
                modified_at=parser.modified_at,
                language=parser.language,
                fetched_at=__import__("datetime").datetime.now(
                    __import__("datetime").timezone.utc
                ).isoformat(),
                etag=response.headers.get("ETag", ""),
                http_last_modified=response.headers.get("Last-Modified", ""),
            )

        raise ValueError("Unable to extract webpage")
