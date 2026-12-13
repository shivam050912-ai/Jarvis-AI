import unittest

from intelligence.claims import ClaimNormalizer, NormalizedClaim


class ClaimNormalizerTests(unittest.TestCase):
    def setUp(self):
        self.normalizer = ClaimNormalizer()

    def test_returns_normalized_claim(self):
        result = self.normalizer.normalize("Python stores values.")

        self.assertIsInstance(result, NormalizedClaim)
        self.assertEqual(
            result.original_text,
            "Python stores values.",
        )
        self.assertEqual(
            result.normalized_text,
            "python stores values",
        )

    def test_normalizes_case_and_whitespace(self):
        first = self.normalizer.normalize("Python   stores values")
        second = self.normalizer.normalize("  PYTHON stores   VALUES  ")

        self.assertEqual(first.normalized_text, second.normalized_text)
        self.assertEqual(first.fingerprint, second.fingerprint)

    def test_ignores_terminal_sentence_punctuation(self):
        first = self.normalizer.normalize("Python stores values.")
        second = self.normalizer.normalize("Python stores values!")

        self.assertEqual(first.fingerprint, second.fingerprint)

    def test_preserves_negation(self):
        positive = self.normalizer.normalize("Python is interpreted.")
        negative = self.normalizer.normalize("Python is not interpreted.")

        self.assertNotEqual(
            positive.normalized_text,
            negative.normalized_text,
        )
        self.assertNotEqual(
            positive.fingerprint,
            negative.fingerprint,
        )

    def test_preserves_numbers_and_dates(self):
        result = self.normalizer.normalize(
            "Python was released in 1991."
        )

        self.assertIn("1991", result.normalized_text)

    def test_preserves_internal_punctuation(self):
        result = self.normalizer.normalize(
            "Python 3.14 uses version numbers."
        )

        self.assertIn("3.14", result.normalized_text)

    def test_preserves_original_text(self):
        original = "  Python   stores values.  "
        result = self.normalizer.normalize(original)

        self.assertEqual(result.original_text, original)

    def test_attaches_evidence_id(self):
        result = self.normalizer.normalize(
            "A variable stores data.",
            evidence_id=12,
        )

        self.assertEqual(result.evidence_id, 12)

    def test_fingerprint_is_deterministic(self):
        first = self.normalizer.normalize("Variables store data.")
        second = self.normalizer.normalize("Variables store data.")

        self.assertEqual(first.fingerprint, second.fingerprint)
        self.assertEqual(len(first.fingerprint), 64)

    def test_rejects_non_string_text(self):
        with self.assertRaises(TypeError):
            self.normalizer.normalize(None)

    def test_rejects_empty_claim(self):
        for value in ("", "   ", "...", "!!!"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.normalizer.normalize(value)

    def test_rejects_invalid_evidence_id(self):
        for value in (0, -1, True, "12"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.normalizer.normalize(
                        "A variable stores data.",
                        evidence_id=value,
                    )


if __name__ == "__main__":
    unittest.main()
