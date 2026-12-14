import unittest

from intelligence.spelling import SpellCorrector


class SpellCorrectorTests(unittest.TestCase):
    def setUp(self):
        self.corrector = SpellCorrector()

    def test_corrects_multiple_misspellings_in_one_prompt(self):
        result = self.corrector.correct("whatt is photosynthesia?")
        self.assertEqual(result.corrected, "what is photosynthesis?")
        self.assertEqual(len(result.changes), 2)

    def test_preserves_capitalized_unknown_proper_name_tokens(self):
        self.assertEqual(self.corrector.correct("Gogle Gemini").corrected, "Gogle Gemini")

    def test_preserves_short_tokens_and_acronym_like_words(self):
        self.assertEqual(self.corrector.correct("what ia closures").corrected, "what ia closures")

    def test_preserves_uncertain_multi_edit_name_typo_for_search(self):
        result = self.corrector.correct("who was albert einatein")
        self.assertEqual(result.corrected, "who was albert einatein")

    def test_does_not_rewrite_acronyms_or_short_terms(self):
        self.assertEqual(self.corrector.correct("full form of ISI").corrected, "full form of ISI")
        self.assertEqual(self.corrector.correct("full form of isi").corrected, "full form of isi")
        self.assertEqual(self.corrector.correct("HTML CSS API").corrected, "HTML CSS API")

    def test_does_not_change_correct_proper_names(self):
        self.assertEqual(self.corrector.correct("Google Gemini JARVIS").corrected, "Google Gemini JARVIS")

    def test_transposition_is_corrected(self):
        self.assertEqual(self.corrector.correct("excelllent").corrected, "excellent")

    def test_preserves_valid_words_near_common_spellings(self):
        text = "relativity whats up tuple"
        self.assertEqual(self.corrector.correct(text).corrected, text)

    def test_preserves_valid_domain_words_that_are_missing_from_frequency_list(self):
        text = "what is exponent and Marcos commandos"
        self.assertEqual(self.corrector.correct(text).corrected, text)

    def test_preserves_uncertain_multi_edit_word_for_provider_spelling(self):
        self.assertEqual(self.corrector.correct("can you explane this").corrected, "can you explane this")

    def test_preserves_asexual_as_a_valid_biological_term(self):
        self.assertEqual(
            self.corrector.correct("what is asexual reproduction").corrected,
            "what is asexual reproduction",
        )

    def test_corrects_reproduction_typo_without_changing_asexual(self):
        self.assertEqual(
            self.corrector.correct("what is asexual reprofuction").corrected,
            "what is asexual reproduction",
        )

    def test_rejects_non_string(self):
        with self.assertRaises(TypeError):
            self.corrector.correct(None)


    def test_movie_is_not_corrected_to_move(self):
        result = self.corrector.correct("iron man movie")
        self.assertEqual(result.corrected, "iron man movie")
        self.assertEqual(result.changes, ())


if __name__ == "__main__":
    unittest.main()
