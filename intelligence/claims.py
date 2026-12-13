import hashlib
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class NormalizedClaim:
    original_text: str
    normalized_text: str
    fingerprint: str
    evidence_id: int = None


class ClaimNormalizer:
    OUTER_QUOTES = "\"'“”‘’"
    END_PUNCTUATION = ".!?"

    def normalize(self, text, evidence_id=None):
        if not isinstance(text, str):
            raise TypeError("Claim text must be a string")

        if evidence_id is not None:
            if (
                not isinstance(evidence_id, int)
                or isinstance(evidence_id, bool)
                or evidence_id <= 0
            ):
                raise ValueError("Evidence ID must be a positive integer")

        original = text

        normalized = unicodedata.normalize("NFC", text)
        normalized = " ".join(normalized.split())
        normalized = normalized.strip(self.OUTER_QUOTES)
        normalized = normalized.rstrip(self.END_PUNCTUATION)
        normalized = normalized.strip().casefold()

        if not normalized:
            raise ValueError("Claim text cannot be empty")

        fingerprint = hashlib.sha256(
            normalized.encode("utf-8")
        ).hexdigest()

        return NormalizedClaim(
            original_text=original,
            normalized_text=normalized,
            fingerprint=fingerprint,
            evidence_id=evidence_id,
        )
