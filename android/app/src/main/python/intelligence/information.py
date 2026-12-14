import re
from dataclasses import dataclass

from intelligence.documents import StructuredDocument
from intelligence.research_intelligence import ResearchQueryIntelligence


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
        r"are defined as|was\s+(?=a\s|an\s|the\s)|"
        r"were\s+(?=a\s|an\s|the\s)|is\s+(?=a\s|an\s|the\s)|"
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

        # A definition's grammatical subject should be a compact concept or
        # named entity. Long clause fragments such as
        # "Embedded within the stroma ... which are the site" are incidental
        # prose, not a definition of the topic.
        if len(term.split()) > 6:
            return None

        return term, definition

    def extract(self, document):
        if not isinstance(document, StructuredDocument):
            raise TypeError("Expected a StructuredDocument")

        candidates = []
        document_title = re.split(r"\s+(?:[-|—]\s+)", document.title, maxsplit=1)[0]
        title_terms = set(ResearchQueryIntelligence.normalize_terms(document_title))
        specific_title_terms = title_terms - {
            "research", "overview", "summary", "article",
            "document", "guide", "reference", "notes",
            "untitled", "wikipedia",
        }

        # Treat a search-result snippet or page meta description as a candidate
        # evidence block, but accept only a compact definition whose subject
        # matches the specifically titled page.
        for sentence in self._sentences(document.description):
            definition = self._definition(sentence)
            if definition is None:
                continue
            term_terms = set(ResearchQueryIntelligence.normalize_terms(definition[0]))
            if specific_title_terms and not (term_terms & specific_title_terms):
                continue
            candidates.append(EvidenceCandidate(
                kind="definition",
                text=sentence,
                term=definition[0],
                definition=definition[1],
                section_title="Page description",
                heading_path=(),
                block_indices=(),
                source_url=document.source_url,
                canonical_url=document.canonical_url,
                score=0.88,
            ))

        introductory_paragraphs = 0

        for section_index, section in enumerate(document.sections):
            is_intro = (
                section_index == 0
                or section.title.strip().casefold() in {"introduction", "overview", "lead"}
            )
            for block_index in section.block_indices:
                block = document.blocks[block_index]

                if block.kind == "heading":
                    continue
                if is_intro and block.kind == "paragraph":
                    introductory_paragraphs += 1

                for sentence in self._sentences(block.text):
                    definition = self._definition(sentence)
                    if definition is not None:
                        term_terms = set(ResearchQueryIntelligence.normalize_terms(definition[0]))
                        # On a specifically titled page, the subject of a
                        # definition candidate must connect to the page topic.
                        if specific_title_terms and not (term_terms & specific_title_terms):
                            definition = None

                    if definition is None and is_intro and introductory_paragraphs <= 3 and title_terms:
                        sentence_terms = set(ResearchQueryIntelligence.normalize_terms(sentence))
                        title_coverage = len(title_terms & sentence_terms) / max(1, len(title_terms))
                        starts_with_subject = bool(re.match(
                            r"^" + re.escape(document_title.split()[0]) + r"\b", sentence, re.I
                        )) if document_title.split() else False
                        has_definition_cue = bool(re.search(
                            r"\b(?:is|are|was|were|refers to|means|describes|involves|converts|produces|captures|creates|is the process|is a process|is a type of)\b",
                            sentence, re.I,
                        ))
                        if title_coverage >= 0.67 and starts_with_subject and has_definition_cue:
                            definition = (document_title, sentence)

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
