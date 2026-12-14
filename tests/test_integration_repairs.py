import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core.brain import JARVISBrain
from intelligence.reasoning import ReasoningEngine
from intelligence.reasoning_context import ReasoningContextBuilder
from intelligence.reasoning_models import ReasoningEvidence, ReasoningProblem
from intelligence.logical_inference import LogicalInferenceEngine


class IntegrationRepairTests(unittest.TestCase):
    def _research_report(self):
        return SimpleNamespace(
            plan=SimpleNamespace(
                strategy="single_question", questions=("What is quantum computing?",),
                research_dimensions=(), coverage_goals=(),
            ),
            sources=(), search_errors=(), rejected_results=(),
            queries_attempted=1, search_result_count=0,
            pages_attempted=0, ingested_count=0,
            analysis=None, synthesis=None,
        )

    def _brain(self, auto_research=True):
        # Tests must never depend on the developer's ~/SEIA/database/seia.db.
        # Production JARVIS still uses that database unless explicitly disabled.
        with patch.dict("os.environ", {"JARVIS_DISABLE_WIKIPEDIA": "1"}):
            brain = JARVISBrain(auto_research=auto_research)
        brain.retrieval.retrieve = Mock(return_value=None)
        brain.rag.build_context = Mock(return_value={
            "result_count": 0, "context": "", "sources": []
        })
        brain.rag.retrieve = Mock(return_value=[])
        return brain

    def test_test_brain_does_not_attach_the_users_wikipedia_database(self):
        brain = self._brain()
        self.assertIsNone(brain.wikipedia.db_path)

    def test_general_question_triggers_automatic_research_after_local_miss(self):
        brain = self._brain(auto_research=True)
        engine = Mock()
        engine.research.return_value = self._research_report()
        brain.research_engine = engine
        intent, answer = brain.process("What is quantum computing?")
        engine.research.assert_called_once_with("What is quantum computing?")
        self.assertEqual(intent, "question")
        self.assertEqual(
            answer,
            "I couldn't find enough relevant evidence to provide a reliable answer."
        )

    def test_personal_question_never_triggers_web_research(self):
        brain = self._brain(auto_research=True)
        engine = Mock()
        brain.research_engine = engine
        intent, answer = brain.process("What do you remember about me?")
        engine.research.assert_not_called()
        self.assertEqual(intent, "question")
        self.assertIn("will not send personal information", answer)

    def test_freshness_query_researches_even_when_local_record_exists(self):
        brain = self._brain(auto_research=True)
        brain.retrieval.retrieve.return_value = {
            "source": "stack", "item": {
                "topic": "Python", "content": "An older local note."
            }, "score": 1.0,
        }
        engine = Mock()
        engine.research.return_value = self._research_report()
        brain.research_engine = engine
        brain.process("What is the latest Python version?")
        engine.research.assert_called_once_with("What is the latest Python version?")

    def test_report_save_creates_utf8_text_inside_report_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            brain = self._brain(auto_research=False)
            brain.report_writer = __import__(
                "intelligence.report_writer", fromlist=["ResearchReportWriter"]
            ).ResearchReportWriter(directory)
            brain.last_research_query = "Python research"
            brain.last_research_report_text = "Research findings: café"
            intent, answer = brain.process("save report")
            self.assertEqual(intent, "report_saved")
            path = Path(answer.split(": ", 1)[1])
            self.assertEqual(path.parent, Path(directory))
            self.assertIn("café", path.read_text(encoding="utf-8"))

    def test_report_writer_does_not_allow_path_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            from intelligence.report_writer import ResearchReportWriter
            writer = ResearchReportWriter(directory)
            path = writer.save("topic", "content", filename="../../outside.txt")
            self.assertEqual(path.parent, Path(directory))

    def test_natural_language_decision_requests_scores_instead_of_inventing(self):
        brain = self._brain(auto_research=False)
        intent, answer = brain.process(
            "compare Phone A vs Phone B by battery and camera"
        )
        self.assertEqual(intent, "decision_input")
        self.assertIn("will not invent their scores", answer)
        self.assertIn("Phone A: battery=8, camera=8", answer)

    def test_decision_scores_are_routed_to_weighted_engine(self):
        brain = self._brain(auto_research=False)
        intent, _ = brain.process(
            "compare Phone A vs Phone B by battery and camera"
        )
        self.assertEqual(intent, "decision_input")
        intent, answer = brain.process(
            "Phone A: battery=9, camera=8; Phone B: battery=7, camera=9"
        )
        self.assertEqual(intent, "decision_result")
        self.assertIn("Suggested option:", answer)
        self.assertIn("Phone A", answer)

    def test_incomplete_decision_scores_keep_pending_request(self):
        brain = self._brain(auto_research=False)
        brain.process("compare A vs B by cost and speed")
        intent, answer = brain.process("A: cost=8, speed=7")
        self.assertEqual(intent, "decision_input")
        self.assertIn("Scores are still needed", answer)
        self.assertIsNotNone(brain.pending_decision)

    def test_local_stack_and_knowledge_are_promoted_only_when_requested(self):
        results = [{
            "source": "stack", "item": {"topic": "light", "content": "The light is on."}, "score": 1.0,
        }]
        builder = ReasoningContextBuilder()
        self.assertEqual(builder.build(results)[0].evidence_type, "retrieved")
        self.assertEqual(builder.build(results, promote_local=True)[0].evidence_type, "fact")

    def test_reasoner_detects_positive_and_negative_local_facts(self):
        evidence = (
            ReasoningEvidence("light\nThe light is on.", "fact", source_id="stack:one"),
            ReasoningEvidence("light2\nThe light is not on.", "fact", source_id="stack:two"),
        )
        result = ReasoningEngine().reason(ReasoningProblem("is the light on"), evidence)
        self.assertTrue(result.conflicts)
        self.assertEqual(result.uncertainty, "high")
        self.assertIn("Conflicting evidence", result.text)

    def test_inference_splits_multiple_statements_in_one_record(self):
        evidence = (
            ReasoningEvidence(
                "Weather notes\nIf it rains then the road is wet.\nIt rains.",
                "fact", source_id="stack:weather",
            ),
        )
        results = LogicalInferenceEngine().infer(evidence)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].conclusion, "the road is wet")


    def test_explicit_research_command_blocks_personal_query(self):
        brain = self._brain(auto_research=True)
        engine = Mock()
        brain.research_engine = engine
        intent, answer = brain.process("research my personal project")
        engine.research.assert_not_called()
        self.assertEqual(intent, "research_blocked")
        self.assertIn("will not send personal information", answer)

    def test_failed_new_research_does_not_leave_previous_report_as_latest(self):
        brain = self._brain(auto_research=True)
        brain.last_research_query = "old topic"
        brain.last_research_report_text = "old report"
        engine = Mock()
        engine.research.side_effect = RuntimeError("network unavailable")
        brain.research_engine = engine
        intent, answer = brain.process("What is quantum computing?")
        self.assertEqual(intent, "question")
        self.assertEqual(brain.last_research_query, "quantum computing")
        self.assertIn("network unavailable", brain.last_research_report_text)
        self.assertNotEqual(brain.last_research_report_text, "old report")


if __name__ == "__main__":
    unittest.main()
