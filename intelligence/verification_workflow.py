from dataclasses import dataclass

from intelligence.claim_store import ClaimStore
from intelligence.evidence_matcher import EvidenceMatcher
from intelligence.verification import VerificationEngine
from intelligence.verification_store import VerificationStore


@dataclass(frozen=True)
class VerificationWorkflowResult:
    claim_id: int
    run_id: int
    verification: object
    matches: tuple


class VerificationWorkflow:
    WORKFLOW_VERSION = "claim-workflow-v1"

    def __init__(
        self,
        claim_store=None,
        matcher=None,
        engine=None,
        verification_store=None,
    ):
        self.claim_store = (
            claim_store if claim_store is not None
            else ClaimStore()
        )

        database = getattr(self.claim_store, "database", None)
        db_path = getattr(database, "db_path", None)

        self.matcher = (
            matcher if matcher is not None
            else EvidenceMatcher(self.claim_store.normalizer)
        )
        self.engine = (
            engine if engine is not None
            else VerificationEngine()
        )
        self.verification_store = (
            verification_store if verification_store is not None
            else VerificationStore(db_path)
        )

    def verify(
        self,
        claim_text,
        search_complete=False,
        source_groups=None,
    ):
        if source_groups is not None and not isinstance(source_groups, dict):
            raise TypeError("Source groups must be a dictionary")

        claim = self.claim_store.find_claim(claim_text)

        if claim is None:
            raise ValueError("Claim does not exist")

        evidence = claim["evidence"]
        matches = self.matcher.match_many(
            claim["normalized_text"],
            evidence,
        )

        evidence_ids = {item["id"] for item in evidence}
        groups = source_groups if source_groups is not None else {}
        normalized_groups = {}

        for evidence_id, group in groups.items():
            if (
                not isinstance(evidence_id, int)
                or isinstance(evidence_id, bool)
                or evidence_id <= 0
            ):
                raise ValueError("Invalid source-group evidence ID")

            if evidence_id not in evidence_ids:
                raise ValueError("Source group references unrelated evidence")

            if not isinstance(group, str) or not group.strip():
                raise ValueError("Invalid source group")

            normalized_groups[evidence_id] = group.strip()

        findings = []
        engine_evidence = []

        for match in matches:
            group = normalized_groups.get(match.evidence_id)

            findings.append({
                "evidence_id": match.evidence_id,
                "stance": match.stance,
                "source_group": group,
            })

            engine_evidence.append({
                "stance": match.stance,
                "source_group": group,
            })

        result = self.engine.verify(
            engine_evidence,
            search_complete=search_complete,
        )

        method_version = (
            self.WORKFLOW_VERSION
            + "+"
            + self.matcher.METHOD_VERSION
        )

        run_id = self.verification_store.save(
            claim["id"],
            result,
            findings,
            method_version=method_version,
        )

        return VerificationWorkflowResult(
            claim_id=claim["id"],
            run_id=run_id,
            verification=result,
            matches=matches,
        )

    def get_history(self, claim_text):
        claim = self.claim_store.find_claim(claim_text)

        if claim is None:
            raise ValueError("Claim does not exist")

        return self.verification_store.get_history(claim["id"])
