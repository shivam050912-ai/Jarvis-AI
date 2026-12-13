import tempfile
import unittest
from pathlib import Path

from intelligence.claim_store import ClaimStore
from intelligence.evidence_store import EvidenceStore
from types import SimpleNamespace


class ClaimStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        path = Path(self.temp.name) / "claims.db"
        self.evidence = EvidenceStore(path)
        self.store = ClaimStore(path)
        self.candidate = SimpleNamespace(
            kind="key_statement",
            text="Python stores values.",
            term="",
            definition="",
            section_title="Python",
            heading_path=("Python",),
            block_indices=(1,),
            source_url="https://example.com/python",
            canonical_url="https://example.com/python",
            score=0.75,
        )
        self.evidence.save_candidates(1, [self.candidate])

    def tearDown(self):
        self.temp.cleanup()

    def test_links_evidence_to_claim(self):
        records = self.evidence.get_for_document(1)
        self.assertEqual(self.store.link_evidence(records), 1)
        self.assertEqual(self.store.count(), 1)
        self.assertEqual(self.store.count_links(), 1)

    def test_finds_claim_with_original_evidence(self):
        records = self.evidence.get_for_document(1)
        self.store.link_evidence(records)
        result = self.store.find_claim("PYTHON stores values!")

        self.assertIsNotNone(result)
        self.assertEqual(result["normalized_text"], "python stores values")
        self.assertEqual(len(result["evidence"]), 1)
        self.assertEqual(
            result["evidence"][0]["source_url"],
            "https://example.com/python",
        )

    def test_duplicate_link_is_ignored(self):
        records = self.evidence.get_for_document(1)
        self.store.link_evidence(records)
        self.assertEqual(self.store.link_evidence(records), 0)
        self.assertEqual(self.store.count_links(), 1)

    def test_different_claims_remain_separate(self):
        first = self.evidence.get_for_document(1)
        self.store.link_evidence(first)

        self.assertIsNone(self.store.find_claim("Python does not store values."))
        self.assertEqual(self.store.count(), 1)

    def test_invalid_evidence_id_is_rejected(self):
        with self.assertRaises(ValueError):
            self.store.link_evidence([{"id": 0, "text": "A claim"}])

    def test_invalid_record_is_rejected(self):
        with self.assertRaises(TypeError):
            self.store.link_evidence(["invalid"])

    def test_failed_link_rolls_back(self):
        records = self.evidence.get_for_document(1)
        records.append({"id": 99999, "text": "Another claim"})

        with self.assertRaisesRegex(ValueError, "does not exist"):
            self.store.link_evidence(records)

        self.assertEqual(self.store.count(), 0)
        self.assertEqual(self.store.count_links(), 0)


if __name__ == "__main__":
    unittest.main()
