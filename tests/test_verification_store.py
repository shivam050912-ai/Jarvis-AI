import tempfile
import unittest
from pathlib import Path

from types import SimpleNamespace

from intelligence.claim_store import ClaimStore
from intelligence.evidence_store import EvidenceStore
from intelligence.verification_store import VerificationStore
from intelligence.verification import (
    SUPPORTED,
    INSUFFICIENT_EVIDENCE,
    SUPPORTS,
)


class VerificationStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        path = Path(self.temp.name) / "verification.db"

        self.evidence = EvidenceStore(path)
        self.claims = ClaimStore(path)
        self.store = VerificationStore(path)

        candidate = SimpleNamespace(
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

        self.evidence.save_candidates(1, [candidate])
        records = self.evidence.get_for_document(1)
        self.claims.link_evidence(records)

        self.claim = self.claims.find_claim("Python stores values.")
        self.claim_id = self.claim["id"]
        self.evidence_id = self.claim["evidence"][0]["id"]

        self.result = SimpleNamespace(
            status=INSUFFICIENT_EVIDENCE,
            rationale="Not enough independent evidence.",
            evidence_count=1,
        )

        self.findings = [{
            "evidence_id": self.evidence_id,
            "stance": SUPPORTS,
            "source_group": "publisher_a",
        }]

    def tearDown(self):
        self.temp.cleanup()

    def test_saves_verification_run(self):
        run_id = self.store.save(
            self.claim_id, self.result, self.findings
        )

        self.assertEqual(run_id, 1)
        self.assertEqual(self.store.count_runs(), 1)
        self.assertEqual(self.store.count_findings(), 1)

    def test_retrieves_verification_history(self):
        self.store.save(self.claim_id, self.result, self.findings)

        history = self.store.get_history(self.claim_id)

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["status"], INSUFFICIENT_EVIDENCE)
        self.assertEqual(
            history[0]["findings"][0]["source_group"],
            "publisher_a",
        )

    def test_preserves_multiple_runs(self):
        self.store.save(self.claim_id, self.result, self.findings)

        second = SimpleNamespace(
            status=SUPPORTED,
            rationale="Two independent sources support the claim.",
            evidence_count=1,
        )

        self.store.save(
            self.claim_id, second, self.findings, method_version="v2"
        )

        history = self.store.get_history(self.claim_id)

        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["status"], INSUFFICIENT_EVIDENCE)
        self.assertEqual(history[1]["status"], SUPPORTED)

    def test_rejects_missing_claim(self):
        with self.assertRaisesRegex(ValueError, "Claim does not exist"):
            self.store.save(999, self.result, self.findings)

    def test_rejects_unlinked_evidence(self):
        with self.assertRaisesRegex(ValueError, "not linked"):
            self.store.save(
                self.claim_id,
                self.result,
                [{
                    "evidence_id": 999,
                    "stance": SUPPORTS,
                    "source_group": "publisher_a",
                }],
            )

    def test_rejects_invalid_status(self):
        invalid = SimpleNamespace(
            status="MAYBE",
            rationale="Unknown",
            evidence_count=1,
        )

        with self.assertRaises(ValueError):
            self.store.save(self.claim_id, invalid, self.findings)

    def test_rejects_mismatched_evidence_count(self):
        invalid = SimpleNamespace(
            status=SUPPORTED,
            rationale="Mismatch",
            evidence_count=2,
        )

        with self.assertRaisesRegex(ValueError, "does not match"):
            self.store.save(self.claim_id, invalid, self.findings)

    def test_rejects_duplicate_evidence(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.store.save(
                self.claim_id,
                self.result,
                self.findings * 2,
            )

    def test_failed_save_rolls_back(self):
        findings = self.findings + [{
            "evidence_id": 999,
            "stance": SUPPORTS,
            "source_group": "publisher_b",
        }]

        invalid = SimpleNamespace(
            status=SUPPORTED,
            rationale="Test rollback",
            evidence_count=2,
        )

        with self.assertRaisesRegex(ValueError, "not linked"):
            self.store.save(self.claim_id, invalid, findings)

        self.assertEqual(self.store.count_runs(), 0)
        self.assertEqual(self.store.count_findings(), 0)

    def test_rejects_unhashable_stance(self):
        findings = [{
            "evidence_id": self.evidence_id,
            "stance": [],
            "source_group": "publisher_a",
        }]
        with self.assertRaises(ValueError):
            self.store.save(self.claim_id, self.result, findings)

    def test_rejects_boolean_evidence_count(self):
        invalid = SimpleNamespace(
            status=INSUFFICIENT_EVIDENCE,
            rationale="Invalid count",
            evidence_count=True,
        )
        with self.assertRaises(ValueError):
            self.store.save(self.claim_id, invalid, self.findings)

    def test_normalizes_source_group_before_persistence(self):
        findings = [{
            "evidence_id": self.evidence_id,
            "stance": SUPPORTS,
            "source_group": " publisher_a ",
        }]
        self.store.save(self.claim_id, self.result, findings)
        history = self.store.get_history(self.claim_id)
        self.assertEqual(
            history[0]["findings"][0]["source_group"],
            "publisher_a",
        )

    def test_invalid_claim_id_rejected(self):
        with self.assertRaises(ValueError):
            self.store.get_history(0)


if __name__ == "__main__":
    unittest.main()
