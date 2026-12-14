import json
import unittest
from pathlib import Path


class SearchQuerySuiteTests(unittest.TestCase):
    def test_human_review_suite_has_one_hundred_valid_cases(self):
        path = Path(__file__).resolve().parents[1] / "benchmarks" / "search_quality_suite.json"
        suite = json.loads(path.read_text(encoding="utf-8"))
        cases = suite["cases"]

        self.assertEqual(suite["case_count"], 100)
        self.assertEqual(len(cases), 100)
        self.assertEqual(len({item["id"] for item in cases}), 100)
        self.assertEqual(len({item["query"] for item in cases}), 100)
        self.assertTrue(all(
            item.get("query", "").strip()
            and item.get("expected_topic", "").strip()
            and item.get("expected_behavior") in {
                "answer", "clarify", "conversation", "do_not_search", "fresh_research"
            }
            for item in cases
        ))
        self.assertTrue(any(item["query"] == "What is asexual reprofuction?" for item in cases))
        self.assertTrue(any(item["query"] == "jsjjs" for item in cases))


if __name__ == "__main__":
    unittest.main()
