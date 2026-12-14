import unittest
from dataclasses import FrozenInstanceError

from intelligence.research_planner import (
    ResearchPlan,
    ResearchPlanner,
)


class ResearchPlannerTests(unittest.TestCase):
    def setUp(self):
        self.planner = ResearchPlanner()

    def test_simple_question_stays_single(self):
        result = self.planner.plan("What is Python?")
        self.assertEqual(result.strategy, "single_question")
        self.assertEqual(result.questions, ("What is Python?",))

    def test_comparison_is_decomposed(self):
        result = self.planner.plan(
            "Compare Python and Java"
        )
        self.assertEqual(result.strategy, "comparison")
        self.assertEqual(len(result.questions), 4)
        self.assertIn("What is Python?", result.questions)
        self.assertIn("What is Java?", result.questions)

    def test_difference_question_is_decomposed(self):
        result = self.planner.plan(
            "Difference between lists and tuples"
        )
        self.assertEqual(result.strategy, "comparison")
        self.assertEqual(len(result.questions), 4)

    def test_pros_and_cons_are_decomposed(self):
        result = self.planner.plan(
            "Pros and cons of renewable energy"
        )
        self.assertEqual(result.strategy, "tradeoffs")
        self.assertEqual(len(result.questions), 3)
        self.assertTrue(
            any("benefits" in q for q in result.questions)
        )
        self.assertTrue(
            any("limitations" in q for q in result.questions)
        )

    def test_question_limit_is_respected(self):
        planner = ResearchPlanner(max_questions=2)
        result = planner.plan("Compare Python and Java")
        self.assertEqual(len(result.questions), 2)

    def test_empty_query_is_rejected(self):
        with self.assertRaises(ValueError):
            self.planner.plan("  ")

    def test_invalid_question_limit_is_rejected(self):
        for value in (0, -1, True, 1.5):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    ResearchPlanner(value)

    def test_plan_is_immutable(self):
        result = self.planner.plan("What is Python?")
        self.assertIsInstance(result, ResearchPlan)
        with self.assertRaises(FrozenInstanceError):
            result.strategy = "changed"


    def test_explicit_research_generates_broad_plan(self):
        result = self.planner.plan("Research renewable energy")

        self.assertEqual(result.strategy, "broad_research")
        self.assertEqual(len(result.questions), 5)
        self.assertIn(
            "What is the background and context of renewable energy?",
            result.questions,
        )
        self.assertIn("applications", " ".join(result.research_dimensions))

    def test_deep_dive_generates_research_dimensions(self):
        result = self.planner.plan("Deep dive into Python")

        self.assertEqual(result.strategy, "broad_research")
        self.assertGreater(len(result.research_dimensions), 1)
        self.assertGreater(len(result.coverage_goals), 1)

    def test_broad_research_respects_question_limit(self):
        planner = ResearchPlanner(max_questions=3)
        result = planner.plan("Research renewable energy")

        self.assertEqual(len(result.questions), 3)

    def test_existing_strategies_include_planning_metadata(self):
        comparison = self.planner.plan("Compare Python and Java")
        tradeoffs = self.planner.plan("Pros and cons of solar energy")
        simple = self.planner.plan("What is Python?")

        self.assertTrue(comparison.research_dimensions)
        self.assertTrue(tradeoffs.coverage_goals)
        self.assertTrue(simple.research_dimensions)
        self.assertEqual(simple.strategy, "single_question")


    def test_research_prepositions_are_removed_from_subject(self):
        for query in (
            "Research on renewable energy",
            "Research into renewable energy",
            "Research about renewable energy",
        ):
            with self.subTest(query=query):
                result = self.planner.plan(query)
                self.assertEqual(result.strategy, "broad_research")
                self.assertIn(
                    "What is the background and context of renewable energy?",
                    result.questions,
                )

    def test_research_and_analysis_is_treated_as_a_topic_not_a_command(self):
        result = self.planner.plan("research and analysis wing")

        self.assertEqual(result.strategy, "single_question")
        self.assertEqual(result.questions, ("research and analysis wing",))

    def test_deep_research_into_is_recognized(self):
        result = self.planner.plan("Deep research into Python")

        self.assertEqual(result.strategy, "broad_research")
        self.assertIn(
            "How does Python work?",
            result.questions,
        )

    def test_polite_deep_research_command_is_recognized(self):
        result = self.planner.plan(
            "Please do deep research on climate change"
        )

        self.assertEqual(result.strategy, "broad_research")
        self.assertIn(
            "How does climate change work?",
            result.questions,
        )


if __name__ == "__main__":
    unittest.main()
