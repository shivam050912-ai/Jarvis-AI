import unittest
from types import SimpleNamespace
from intelligence.answer_consensus import AnswerConsensus


class AnswerConsensusTests(unittest.TestCase):
    def finding(self, text, *urls):
        return SimpleNamespace(text=text, canonical_urls=urls, source_urls=urls)

    def test_numeric_digit_word_and_roman_are_equivalent(self):
        self.assertTrue(AnswerConsensus.equivalent("5", "five"))
        self.assertTrue(AnswerConsensus.equivalent("5", "V"))
        self.assertTrue(AnswerConsensus.equivalent("The answer is five.", "The answer is 5."))

    def test_conflicting_numbers_are_not_equivalent(self):
        self.assertFalse(AnswerConsensus.equivalent("The answer is 5", "The answer is 7"))

    def test_negation_is_not_erased(self):
        self.assertFalse(AnswerConsensus.equivalent("Plants produce oxygen", "Plants do not produce oxygen"))

    def test_close_definition_paraphrases_can_group(self):
        first = "Photosynthesis is the process by which plants make food using sunlight"
        second = "Photosynthesis is the process plants use to make food from sunlight"
        self.assertTrue(AnswerConsensus.equivalent(first, second))

    def test_same_domain_does_not_cast_multiple_votes(self):
        items = [
            self.finding("5", "https://a.example/one", "https://a.example/two"),
            self.finding("five", "https://b.example/answer"),
        ]
        decision = AnswerConsensus.decide(items, "answer")
        self.assertIsNotNone(decision.winner)
        self.assertEqual(decision.winner.votes, 2)

    def test_strict_majority_wins_and_conflict_stays_separate(self):
        items = [
            self.finding("5", "https://a.example/a"),
            self.finding("five", "https://b.example/b"),
            self.finding("V", "https://c.example/c"),
            self.finding("7", "https://d.example/d"),
            self.finding("seven", "https://e.example/e"),
        ]
        decision = AnswerConsensus.decide(items, "answer")
        self.assertIsNotNone(decision.winner)
        self.assertEqual(decision.winner.votes, 3)
        self.assertEqual(decision.groups[1].votes, 2)

    def test_plurality_without_majority_does_not_choose_a_winner(self):
        items = [
            self.finding("5", "https://a.example/a"),
            self.finding("five", "https://b.example/b"),
            self.finding("V", "https://c.example/c"),
            self.finding("7", "https://d.example/d"),
            self.finding("seven", "https://e.example/e"),
            self.finding("9", "https://f.example/f"),
        ]
        decision = AnswerConsensus.decide(items, "answer")
        self.assertIsNone(decision.winner)
        self.assertFalse(decision.tied)
        self.assertIn("strict majority", decision.reason)

    def test_tie_does_not_choose_a_winner(self):
        items = [
            self.finding("5", "https://a.example/a"),
            self.finding("five", "https://b.example/b"),
            self.finding("7", "https://c.example/c"),
            self.finding("seven", "https://d.example/d"),
        ]
        decision = AnswerConsensus.decide(items, "answer")
        self.assertIsNone(decision.winner)
        self.assertTrue(decision.tied)

    def test_one_source_is_not_called_a_majority(self):
        decision = AnswerConsensus.decide([self.finding("5", "https://a.example/a")], "answer")
        self.assertIsNone(decision.winner)


if __name__ == "__main__":
    unittest.main()
