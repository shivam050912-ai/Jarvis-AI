from dataclasses import dataclass

from tools.search.extractor import ExtractionResult, WebPageExtractor
from intelligence.pipeline import DocumentPipeline, DocumentProcessingResult
from intelligence.document_store import DocumentStore
from intelligence.evidence_store import EvidenceStore
from intelligence.claim_store import ClaimStore


@dataclass(frozen=True)
class DocumentIngestionResult:
    extraction: ExtractionResult
    processing: DocumentProcessingResult
    document_id: int

    @property
    def chunk_count(self):
        return self.processing.chunk_count

    @property
    def candidate_count(self):
        return self.processing.candidate_count


class DocumentIngestion:
    def __init__(self, extractor=None, pipeline=None, store=None, evidence_store=None):
        self.extractor = (
            extractor if extractor is not None
            else WebPageExtractor(timeout=7)
        )
        self.pipeline = (
            pipeline if pipeline is not None
            else DocumentPipeline()
        )
        self.store = (
            store if store is not None
            else DocumentStore()
        )
        database = getattr(self.store, "database", None)
        db_path = getattr(database, "db_path", None)
        self.evidence_store = (
            evidence_store if evidence_store is not None
            else EvidenceStore(db_path)
        )
        self.claim_store = ClaimStore(db_path)

    def ingest_url(self, url):
        extraction = self.extractor.extract(url)
        return self.ingest_extraction(extraction)

    def ingest_extraction(self, extraction):
        processing = self.pipeline.process(extraction)
        if not processing.chunks:
            raise ValueError(
                "The webpage contained no usable text; the stored document was left unchanged."
            )
        with self.store.connect() as db:
            document_id = self.store.save(
                processing,
                connection=db,
            )
            self.evidence_store.save_candidates(
                document_id,
                processing.candidates,
                processing.document.title,
                connection=db,
            )
            records = self.evidence_store.get_for_document(
                document_id,
                connection=db,
            )
            self.claim_store.link_evidence(records, connection=db)

        return DocumentIngestionResult(
            extraction=extraction,
            processing=processing,
            document_id=document_id,
        )
