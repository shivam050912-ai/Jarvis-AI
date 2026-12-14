from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentBlock:
    kind: str
    text: str
    level: int = 0

    def __post_init__(self):
        if self.kind not in {"heading", "paragraph", "list_item", "table_row"}:
            raise ValueError("Unsupported document block type")
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("Block text cannot be empty")
        if self.kind == "heading":
            if not isinstance(self.level, int) or isinstance(self.level, bool) or not 1 <= self.level <= 6:
                raise ValueError("Heading level must be between 1 and 6")
        elif self.level != 0:
            raise ValueError("Only headings can have a level")


@dataclass(frozen=True)
class DocumentSection:
    title: str
    heading_path: tuple
    content: str
    block_indices: tuple
    source_url: str
    canonical_url: str


@dataclass(frozen=True)
class StructuredDocument:
    title: str
    source_url: str
    canonical_url: str
    description: str
    blocks: tuple
    sections: tuple
    author: str = ""
    published_at: str = ""
    modified_at: str = ""
    language: str = ""
    fetched_at: str = ""
    etag: str = ""
    http_last_modified: str = ""


class DocumentIntelligence:
    def build_from_extraction(self, extraction):
        required = ("url", "title", "description", "canonical_url", "blocks")
        if any(not hasattr(extraction, name) for name in required):
            raise TypeError("Invalid extraction result")

        for name in ("url", "title", "description", "canonical_url"):
            if not isinstance(getattr(extraction, name), str):
                raise TypeError(f"Extraction {name} must be a string")

        if not extraction.url.strip():
            raise ValueError("Source URL is required")

        try:
            extracted_blocks = tuple(extraction.blocks)
        except TypeError as exc:
            raise TypeError("Extraction blocks must be iterable") from exc

        blocks = []
        for block in extracted_blocks:
            if not all(hasattr(block, name) for name in ("kind", "text", "level")):
                raise TypeError("Invalid extracted block")
            blocks.append(DocumentBlock(block.kind, block.text, block.level))

        # Some sites render their article body in generic div containers,
        # which do not yield structured paragraph blocks. Preserve the
        # extractor's cleaned text instead of silently storing an empty page.
        if not blocks:
            extracted_text = getattr(extraction, "text", "")
            if extracted_text is not None and not isinstance(extracted_text, str):
                raise TypeError("Extraction text must be a string")
            if isinstance(extracted_text, str) and extracted_text.strip():
                blocks.append(DocumentBlock("paragraph", extracted_text.strip()))

        return self.build(
            title=extraction.title.strip() or "Untitled document",
            source_url=extraction.url,
            description=extraction.description,
            canonical_url=extraction.canonical_url,
            blocks=blocks,
            author=getattr(extraction, "author", ""),
            published_at=getattr(extraction, "published_at", ""),
            modified_at=getattr(extraction, "modified_at", ""),
            language=getattr(extraction, "language", ""),
            fetched_at=getattr(extraction, "fetched_at", ""),
            etag=getattr(extraction, "etag", ""),
            http_last_modified=getattr(extraction, "http_last_modified", ""),
        )

    def build(self, title, source_url, blocks, description="", canonical_url="",
              author="", published_at="", modified_at="", language="",
              fetched_at="", etag="", http_last_modified=""):
        if not isinstance(title, str) or not title.strip():
            raise ValueError("Document title is required")
        if not isinstance(source_url, str) or not source_url.strip():
            raise ValueError("Source URL is required")
        if not isinstance(description, str):
            raise TypeError("Document description must be a string")
        if not isinstance(canonical_url, str):
            raise TypeError("Canonical URL must be a string")

        try:
            blocks = tuple(blocks)
        except TypeError as exc:
            raise TypeError("Document blocks must be iterable") from exc
        if any(not isinstance(block, DocumentBlock) for block in blocks):
            raise TypeError("All blocks must be DocumentBlock objects")

        headings = []
        sections = []
        current = None

        def finish():
            if current is None:
                return
            sections.append(DocumentSection(
                title=current["title"],
                heading_path=tuple(item[1] for item in headings),
                content="\n".join(current["content"]),
                block_indices=tuple(current["indices"]),
                source_url=source_url,
                canonical_url=canonical_url or source_url,
            ))

        for index, block in enumerate(blocks):
            if block.kind == "heading":
                finish()
                headings[:] = [
                    item for item in headings if item[0] < block.level
                ]
                headings.append((block.level, block.text.strip()))
                current = {
                    "title": block.text.strip(),
                    "content": [],
                    "indices": [index],
                }
                continue

            if current is None:
                current = {
                    "title": "Introduction",
                    "content": [],
                    "indices": [],
                }

            text = block.text.strip()
            if block.kind == "list_item":
                text = "- " + text
            elif block.kind == "table_row":
                text = "| " + text

            current["content"].append(text)
            current["indices"].append(index)

        finish()

        return StructuredDocument(
            title=title.strip(),
            source_url=source_url,
            canonical_url=canonical_url or source_url,
            description=description.strip(),
            blocks=blocks,
            sections=tuple(sections),
            author=author,
            published_at=published_at,
            modified_at=modified_at,
            language=language,
            fetched_at=fetched_at,
            etag=etag,
            http_last_modified=http_last_modified,
        )
