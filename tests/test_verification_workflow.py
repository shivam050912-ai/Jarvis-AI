import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from intelligence.claim_store import ClaimStore
from intelligence.evidence_store import EvidenceStore
from intelligence.verification import (
    INSUFFICIENT_EVIDENCE,
    SUPPORTED,
    SUPPORTS,
)
from intelligence.verification_store import VerificationStore
from intelligence.verification_workflow import (
    VerificationWorkflow,
    VerificationWorkflowResult,
)


class VerificationWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        path = Path(self.temp.name) / "workflow.db"

        self.evidence = EvidenceStore(path)
        self.claims = ClaimStore(path)
        self.history = VerificationStore(path)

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

        self.claim_text = "Python stores values."
        self.claim = self.claims.find_claim(self.claim_text)
        self.evidence_id = self.claim["evidence"][0]["id"]

        self.workflow = VerificationWorkflow(
            claim_store=self.claims,
            verification_store=self.history,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_verifies_and_persists_claim(self):
        result = self.workflow.verify(self.claim_text)

        self.assertIsInstance(result, VerificationWorkflowResult)
        self.assertEqual(result.claim_id, self.claim["id"])
        self.assertEqual(result.run_id, 1)
        self.assertEqual(
            result.verification.status,
            INSUFFICIENT_EVIDENCE,
        )
        self.assertEqual(result.matches[0].stance, SUPPORTS)
        self.assertEqual(self.history.count_runs(), 1)
        self.assertEqual(self.history.count_findings(), 1)

    def test_unassigned_sources_are_not_independent(self):
        result = self.workflow.verify(self.claim_text)

        history = self.workflow.get_history(self.claim_text)
        finding = history[0]["findings"][0]

        self.assertEqual(
            result.verification.status,
            INSUFFICIENT_EVIDENCE,
        )
        self.assertIsNone(finding["source_group"])

    def test_two_explicit_groups_can_support_claim(self):
        second = SimpleNamespace(
            kind="key_statement",
            text="Python stores values.",
            term="",
            definition="",
            section_title="Python basics",
            heading_path=("Python basics",),
            block_indices=(2,),
            source_url="https://another.example/python",
            canonical_url="https://another.example/python",
            score=0.80,
        )

        self.evidence.save_candidates(1, [second])
        records = self.evidence.get_for_document(1)
        self.claims.link_evidence(records)

        claim = self.claims.find_claim(self.claim_text)
        ids = [item["id"] for item in claim["evidence"]]

        result = self.workflow.verify(
            self.claim_text,
            source_groups={
                ids[0]: "publisher_a",
                ids[1]: "publisher_b",
            },
        )

        self.assertEqual(
            result.verification.status,
            SUPPORTED,
        )
        self.assertEqual(len(result.matches), 2)

    def test_one_group_does_not_establish_independence(self):
        result = self.workflow.verify(
            self.claim_text,
            source_groups={
                self.evidence_id: "publisher_a",
            },
        )

        self.assertEqual(
            result.verification.status,
            INSUFFICIENT_EVIDENCE,
        )

    def test_history_preserves_multiple_runs(self):
        self.workflow.verify(self.claim_text)
        self.workflow.verify(self.claim_text)

        history = self.workflow.get_history(self.claim_text)

        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["id"], 1)
        self.assertEqual(history[1]["id"], 2)

    def test_rejects_unknown_claim(self):
        with self.assertRaisesRegex(ValueError, "Claim does not exist"):
            self.workflow.verify("Unknown claim")

    def test_rejects_invalid_source_groups(self):
        with self.assertRaises(TypeError):
            self.workflow.verify(
                self.claim_text,
                source_groups=[],
            )

    def test_rejects_unrelated_evidence_mapping(self):
        with self.assertRaisesRegex(ValueError, "unrelated evidence"):
            self.workflow.verify(
                self.claim_text,
                source_groups={999: "publisher_a"},
            )

    def test_rejects_blank_source_group(self):
        with self.assertRaisesRegex(ValueError, "Invalid source group"):
            self.workflow.verify(
                self.claim_text,
                source_groups={self.evidence_id: " "},
            )


if __name__ == "__main__":
    unittest.main()
