import re
from dataclasses import dataclass

from intelligence.documents import StructuredDocument


@dataclass(frozen=True)
class EvidenceCandidate:
    kind: str
    text: str
    term: str
    definition: str
    section_title: str
    heading_path: tuple
    block_indices: tuple
    source_url: str
    canonical_url: str
    score: float


class InformationExtractor:
    DEFINITION_PATTERN = re.compile(
        r"^(.{2,80}?)\s+"
        r"(is defined as|is known as|refers to|refers|means|"
        r"are defined as|is\s+(?=a\s|an\s|the\s)|"
        r"are\s+(?=a\s|an\s|the\s))(.+)$",
        re.IGNORECASE,
    )

    KEY_SIGNALS = (
        "important", "therefore", "because", "consists of",
        "for example", "such as", "in contrast", "however",
        "must", "should", "in general", "as a result",
        "this means", "the main purpose",
    )

    def _sentences(self, text):
        return tuple(
            part.strip()
            for part in re.split(r"(?<=[.!?])\s+", text.strip())
            if part.strip()
        )

    def _definition(self, sentence):
        match = self.DEFINITION_PATTERN.match(sentence)

        if not match:
            return None

        term = match.group(1).strip(" ,:;.")
        definition = match.group(3).strip()

        if not term or not definition:
            return None

        if len(term.split()) > 10:
            return None

        return term, definition

    def extract(self, document):
        if not isinstance(document, StructuredDocument):
            raise TypeError("Expected a StructuredDocument")

        candidates = []

        for section_index, section in enumerate(document.sections):
            for block_index in section.block_indices:
                block = document.blocks[block_index]

                if block.kind == "heading":
                    continue

                for sentence in self._sentences(block.text):
                    definition = self._definition(sentence)

                    if definition:
                        kind = "definition"
                        term, meaning = definition
                        score = 0.85
                    else:
                        lowered = sentence.lower()
                        signals = [
                            signal for signal in self.KEY_SIGNALS
                            if signal in lowered
                        ]

                        if not signals:
                            continue

                        kind = "key_statement"
                        term = ""
                        meaning = ""
                        score = min(0.75 + 0.05 * len(signals), 0.95)

                    candidates.append(EvidenceCandidate(
                        kind=kind,
                        text=sentence,
                        term=term,
                        definition=meaning,
                        section_title=section.title,
                        heading_path=section.heading_path,
                        block_indices=(block_index,),
                        source_url=section.source_url,
                        canonical_url=section.canonical_url,
                        score=score,
                    ))

        return tuple(candidates)
