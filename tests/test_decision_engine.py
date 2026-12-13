import unittest

from intelligence.decision_engine import (
    DecisionCriterion,
    DecisionAlternative,
    DecisionEngine,
)


class DecisionEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = DecisionEngine()

    def test_weighted_comparison(self):
        result = self.engine.compare(
            [
                DecisionAlternative("A", {"quality": 9, "cost": 8}),
                DecisionAlternative("B", {"quality": 7, "cost": 5}),
            ],
            [
                DecisionCriterion("quality", 2),
                DecisionCriterion("cost", 1, maximize=False),
            ],
        )
        self.assertEqual(result.winner, "A")
        self.assertEqual(result.tied, ())

    def test_cost_minimization(self):
        result = self.engine.compare(
            [
                DecisionAlternative("Cheap", {"cost": 3}),
                DecisionAlternative("Expensive", {"cost": 8}),
            ],
            [DecisionCriterion("cost", maximize=False)],
        )
        self.assertEqual(result.winner, "Cheap")

    def test_detects_tie(self):
        result = self.engine.compare(
            [
                DecisionAlternative("A", {"quality": 8}),
                DecisionAlternative("B", {"quality": 8}),
            ],
            [DecisionCriterion("quality")],
        )
        self.assertEqual(result.winner, "")
        self.assertEqual(result.tied, ("A", "B"))

    def test_rejects_missing_scores(self):
        with self.assertRaises(ValueError):
            self.engine.compare(
                [
                    DecisionAlternative("A", {"quality": 8}),
                    DecisionAlternative("B", {}),
                ],
                [DecisionCriterion("quality")],
            )

    def test_rejects_unknown_scores(self):
        with self.assertRaises(ValueError):
            self.engine.compare(
                [
                    DecisionAlternative("A", {"quality": 8, "speed": 9}),
                    DecisionAlternative("B", {"quality": 7}),
                ],
                [DecisionCriterion("quality")],
            )

    def test_rejects_out_of_range_scores(self):
        with self.assertRaises(ValueError):
            self.engine.compare(
                [
                    DecisionAlternative("A", {"quality": 11}),
                    DecisionAlternative("B", {"quality": 5}),
                ],
                [DecisionCriterion("quality")],
            )

    def test_requires_two_alternatives(self):
        with self.assertRaises(ValueError):
            self.engine.compare(
                [DecisionAlternative("A", {"quality": 8})],
                [DecisionCriterion("quality")],
            )

    def test_rejects_invalid_weights(self):
        for weight in (0, -1, float("inf")):
            with self.subTest(weight=weight):
                with self.assertRaises(ValueError):
                    DecisionCriterion("quality", weight)

    def test_scores_are_immutable(self):
        alternative = DecisionAlternative("A", {"quality": 8})
        with self.assertRaises(TypeError):
            alternative.scores["quality"] = 10

    def test_uncertainty_is_preference_dependent(self):
        result = self.engine.compare(
            [
                DecisionAlternative("A", {"quality": 8}),
                DecisionAlternative("B", {"quality": 6}),
            ],
            [DecisionCriterion("quality")],
        )
        self.assertEqual(result.uncertainty, "preference_dependent")

    def test_rejects_boolean_scores(self):
        with self.assertRaises(ValueError):
            DecisionAlternative("A", {"quality": True})

    def test_rejects_duplicate_criteria(self):
        with self.assertRaises(ValueError):
            self.engine.compare(
                [
                    DecisionAlternative("A", {"quality": 8}),
                    DecisionAlternative("B", {"quality": 7}),
                ],
                [
                    DecisionCriterion("quality"),
                    DecisionCriterion("quality"),
                ],
            )

    def test_rejects_duplicate_alternatives(self):
        with self.assertRaises(ValueError):
            self.engine.compare(
                [
                    DecisionAlternative("A", {"quality": 8}),
                    DecisionAlternative("A", {"quality": 7}),
                ],
                [DecisionCriterion("quality")],
            )


if __name__ == "__main__":
    unittest.main()
