import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from intelligence.evidence_store import EvidenceStore


class EvidenceStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = EvidenceStore(
            Path(self.temp.name) / "evidence.db"
        )
        self.candidate = SimpleNamespace(
            kind="definition",
            text="A variable is a named storage location.",
            term="variable",
            definition="A named storage location.",
            section_title="Variables",
            heading_path=("Python", "Variables"),
            block_indices=(2,),
            source_url="https://example.com/python",
            canonical_url="https://example.com/python",
            score=0.85,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_saves_evidence_with_provenance(self):
        saved = self.store.save_candidates(
            1, [self.candidate], "Python Research"
        )

        self.assertEqual(saved, 1)
        self.assertEqual(self.store.count(), 1)

        item = self.store.get_for_document(1)[0]
        self.assertEqual(item["text"], self.candidate.text)
        self.assertEqual(item["term"], "variable")
        self.assertEqual(item["document_title"], "Python Research")
        self.assertEqual(item["heading_path"], ("Python", "Variables"))
        self.assertEqual(item["block_indices"], (2,))
        self.assertEqual(item["source_url"], self.candidate.source_url)
        self.assertEqual(item["canonical_url"], self.candidate.canonical_url)
        self.assertEqual(item["extraction_score"], 0.85)
        self.assertEqual(item["score_type"], "heuristic")

    def test_new_evidence_is_unverified_by_default(self):
        self.store.save_candidates(1, [self.candidate])

        item = self.store.get_for_document(1)[0]

        self.assertEqual(item["verification_status"], "unverified")

    def test_duplicate_ingestion_does_not_duplicate_evidence(self):
        first = self.store.save_candidates(1, [self.candidate])
        second = self.store.save_candidates(1, [self.candidate])

        self.assertEqual(first, 1)
        self.assertEqual(second, 0)
        self.assertEqual(self.store.count(), 1)

    def test_same_sentence_at_different_blocks_is_preserved(self):
        second_candidate = SimpleNamespace(
            **{
                **vars(self.candidate),
                "block_indices": (5,),
            }
        )

        saved = self.store.save_candidates(
            1, [self.candidate, second_candidate]
        )

        self.assertEqual(saved, 2)
        self.assertEqual(self.store.count(), 2)

    def test_different_source_urls_are_preserved(self):
        second_candidate = SimpleNamespace(
            **{
                **vars(self.candidate),
                "source_url": "https://www.example.com/python",
            }
        )

        saved = self.store.save_candidates(
            1, [self.candidate, second_candidate]
        )

        self.assertEqual(saved, 2)
        self.assertEqual(self.store.count(), 2)

    def test_finds_relevant_evidence(self):
        self.store.save_candidates(1, [self.candidate])

        results = self.store.find_evidence("Python variable definition")

        self.assertTrue(results)
        self.assertIn("variable", results[0]["text"].lower())
        self.assertGreater(results[0]["match_score"], 0)

    def test_rejects_invalid_document_id(self):
        with self.assertRaises(ValueError):
            self.store.save_candidates(0, [self.candidate])

    def test_rejects_invalid_score(self):
        invalid = SimpleNamespace(
            **{
                **vars(self.candidate),
                "score": 1.5,
            }
        )

        with self.assertRaises(ValueError):
            self.store.save_candidates(1, [invalid])

        self.assertEqual(self.store.count(), 0)

    def test_rejects_invalid_block_indices(self):
        invalid = SimpleNamespace(
            **{
                **vars(self.candidate),
                "block_indices": (-1,),
            }
        )

        with self.assertRaises(ValueError):
            self.store.save_candidates(1, [invalid])

        self.assertEqual(self.store.count(), 0)


if __name__ == "__main__":
    unittest.main()
