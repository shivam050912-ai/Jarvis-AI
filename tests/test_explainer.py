import tempfile
import unittest
from pathlib import Path

from intelligence.knowledge import KnowledgeBase
from intelligence.explainer import explain
from core.decision import decide

class ExplanationTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "knowledge.db"
        self.knowledge = KnowledgeBase(self.db)
        self.knowledge.save(
            "HTML div tag",
            "A div is a generic container used to group HTML content.",
            purpose="It groups related content for styling and layout.",
            syntax="<div>content</div>",
            example="<div class=\"card\">Hello</div>",
            when_to_use="Use it when a generic block container is needed.",
            cautions="Prefer semantic elements when they describe the content better.",
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_find_div_knowledge(self):
        item = self.knowledge.find("What is a div tag?")
        self.assertIsNotNone(item)
        self.assertIn("container", item["summary"])

    def test_detailed_explanation(self):
        item = self.knowledge.find("div tag")
        answer = explain(item, detailed=True)
        self.assertIn("DETAILED EXPLANATION", answer)
        self.assertIn("When should you use it?", answer)

    def test_detail_followup_intent(self):
        intent, data = decide("explain in detail")
        self.assertEqual(intent, "explain")
        self.assertIsNone(data)

    def test_explicit_explain_topic(self):
        intent, data = decide("explain HTML div tag")
        self.assertEqual(intent, "explain")
        self.assertEqual(data, "HTML div tag")

if __name__ == "__main__":
    unittest.main()
