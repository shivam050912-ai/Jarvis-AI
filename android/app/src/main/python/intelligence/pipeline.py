from dataclasses import dataclass

from tools.search.extractor import ExtractionResult
from intelligence.documents import DocumentIntelligence, StructuredDocument
from intelligence.chunking import DocumentChunk, DocumentChunker
from intelligence.information import EvidenceCandidate, InformationExtractor


@dataclass(frozen=True)
class DocumentProcessingResult:
    extraction: ExtractionResult
    document: StructuredDocument
    chunks: tuple[DocumentChunk, ...]
    candidates: tuple[EvidenceCandidate, ...]

    @property
    def chunk_count(self):
        return len(self.chunks)

    @property
    def candidate_count(self):
        return len(self.candidates)


class DocumentPipeline:
    def __init__(
        self,
        document_intelligence=None,
        chunker=None,
        information_extractor=None,
    ):
        self.document_intelligence = (
            document_intelligence
            if document_intelligence is not None
            else DocumentIntelligence()
        )
        self.chunker = chunker if chunker is not None else DocumentChunker()
        self.information_extractor = (
            information_extractor
            if information_extractor is not None
            else InformationExtractor()
        )

    def process(self, extraction):
        document = self.document_intelligence.build_from_extraction(extraction)
        chunks = self.chunker.chunk(document)
        candidates = self.information_extractor.extract(document)

        return DocumentProcessingResult(
            extraction=extraction,
            document=document,
            chunks=chunks,
            candidates=candidates,
        )
