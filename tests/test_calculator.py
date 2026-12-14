import unittest

from intelligence.calculator import calculate_query


class CalculatorTests(unittest.TestCase):
    def test_basic_arithmetic_questions(self):
        self.assertEqual(calculate_query("what is 2+3"), "5")
        self.assertEqual(calculate_query("what will be 3+4"), "7")
        self.assertEqual(calculate_query("what will we 4+6"), "10")
        self.assertEqual(calculate_query("what will we four plus six"), "10")
        self.assertEqual(calculate_query("what is twenty one minus nine"), "12")
        self.assertEqual(calculate_query("calculate ten divided by two"), "5")
        self.assertEqual(calculate_query("what is 4 times 3"), "12")
        self.assertEqual(calculate_query("how much is 6 + 7"), "13")
        self.assertEqual(calculate_query("2+3"), "5")
        self.assertEqual(calculate_query("calculate (10 - 4) * 2"), "12")
        self.assertEqual(calculate_query("what's 10 / 4"), "2.5")
        self.assertEqual(calculate_query("2^3"), "8")

    def test_does_not_intercept_normal_language_questions(self):
        self.assertIsNone(calculate_query("what is photosynthesis"))
        self.assertIsNone(calculate_query("python programming language"))

    def test_blocks_arbitrary_python(self):
        self.assertIsNone(calculate_query("__import__('os').system('id')"))

    def test_handles_division_by_zero_without_crashing(self):
        self.assertIn("could not evaluate", calculate_query("1/0").lower())

    def test_rejects_excessive_exponents(self):
        self.assertIn("could not evaluate", calculate_query("2**1000").lower())


if __name__ == "__main__":
    unittest.main()
