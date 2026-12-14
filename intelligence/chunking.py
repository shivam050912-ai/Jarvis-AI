from dataclasses import dataclass

from intelligence.documents import StructuredDocument


@dataclass(frozen=True)
class DocumentChunk:
    index: int
    section_index: int
    section_title: str
    heading_path: tuple
    text: str
    block_indices: tuple
    source_url: str
    canonical_url: str


class DocumentChunker:
    def __init__(self, max_chars=1200):
        if (
            not isinstance(max_chars, int)
            or isinstance(max_chars, bool)
            or max_chars < 1
        ):
            raise ValueError("max_chars must be a positive integer")
        self.max_chars = max_chars

    def _split_text(self, text):
        words = text.split()
        pieces = []
        current = []

        for word in words:
            if len(word) > self.max_chars:
                if current:
                    pieces.append(" ".join(current))
                    current = []
                pieces.append(word)
                continue

            candidate = " ".join(current + [word])
            if current and len(candidate) > self.max_chars:
                pieces.append(" ".join(current))
                current = [word]
            else:
                current.append(word)

        if current:
            pieces.append(" ".join(current))

        return pieces

    def chunk(self, document):
        if not isinstance(document, StructuredDocument):
            raise TypeError("Expected a StructuredDocument")

        chunks = []

        for section_index, section in enumerate(document.sections):
            units = []

            for block_index in section.block_indices:
                block = document.blocks[block_index]

                if block.kind == "heading":
                    continue

                text = block.text.strip()
                if block.kind == "list_item":
                    text = "- " + text
                elif block.kind == "table_row":
                    text = "| " + text

                units.extend(
                    (piece, block_index)
                    for piece in self._split_text(text)
                )

            current_text = []
            current_indices = []
            current_length = 0

            def finish():
                if not current_text:
                    return

                chunks.append(DocumentChunk(
                    index=len(chunks),
                    section_index=section_index,
                    section_title=section.title,
                    heading_path=section.heading_path,
                    text="\n".join(current_text),
                    block_indices=tuple(dict.fromkeys(current_indices)),
                    source_url=section.source_url,
                    canonical_url=section.canonical_url,
                ))

            for text, block_index in units:
                extra = len(text) + (1 if current_text else 0)

                if current_text and current_length + extra > self.max_chars:
                    finish()
                    current_text = []
                    current_indices = []
                    current_length = 0

                current_text.append(text)
                current_indices.append(block_index)
                current_length += len(text) + (1 if len(current_text) > 1 else 0)

            finish()

        return tuple(chunks)
