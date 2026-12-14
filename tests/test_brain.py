import unittest
from unittest.mock import Mock, patch

from core.brain import JARVISBrain
from intelligence.decision_engine import (
    DecisionAlternative, DecisionCriterion,
)


class BrainIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.patches = [
            patch("core.brain.StackMemory"),
            patch("core.brain.KnowledgeBase"),
            patch("core.brain.Conversation"),
            patch("core.brain.LearningSession"),
            patch("core.brain.OfflineRetriever"),
            patch("core.brain.DocumentStore"),
            patch("core.brain.RAGEngine"),
            patch("core.brain.ReasoningEngine"),
        ]
        self.mocks = [p.start() for p in self.patches]

        self.addCleanup(self.stop_patches)

        # Deterministic fixture: mocked Wikipedia tests below provide their own
        # articles. Never read the developer's real ~/SEIA database here.
        with patch.dict("os.environ", {"JARVIS_DISABLE_WIKIPEDIA": "1"}):
            self.brain = JARVISBrain(auto_research=False)
        self.brain.learning.active = False
        self.brain.retrieval.retrieve.return_value = None
        self.brain.rag.build_context.return_value = {
            "result_count": 0,
            "context": "",
            "sources": [],
        }
        self.brain.rag.retrieve.return_value = []
        self.brain.conversation.respond.return_value = "Fallback response"

    def test_provisional_online_finding_is_not_a_final_research_answer(self):
        self.assertFalse(JARVISBrain._is_research_answer(
            "Provisional online finding (not independently corroborated):\n"
            "A weak single-source extract."
        ))


    def test_explicit_online_failure_falls_back_to_local_wikipedia(self):
        from types import SimpleNamespace
        self.brain.auto_research = True
        self.brain._run_deep_research = Mock(return_value=(
            "I couldn't find enough relevant evidence to provide a reliable answer."
        ))
        article = SimpleNamespace(
            title="Iron Man", body="Iron Man is a superhero film about Tony Stark.",
            score=1.0,
        )
        self.brain.wikipedia.search = Mock(return_value=[article])
        self.brain.wikipedia.answer = Mock(return_value=(
            "From the local Simple English Wikipedia article 'Iron Man':\n\n"
            "Iron Man is a superhero film about Tony Stark."
        ))
        intent, answer = self.brain.process("what is iron man movie:online")
        self.assertEqual(intent, "question")
        self.assertIn("Iron Man is a superhero film", answer)
        self.assertIn("Local Simple English Wikipedia database", answer)
        self.brain.wikipedia.search.assert_any_call("iron man")

    def test_explicit_online_failure_falls_back_to_verified_local_knowledge(self):
        self.brain.auto_research = True
        self.brain._run_deep_research = Mock(return_value=(
            "I couldn't find enough relevant evidence to provide a reliable answer."
        ))
        self.brain._find_local_wikipedia_answer = Mock(return_value=None)
        self.brain.retrieval.retrieve.return_value = {
            "source": "knowledge",
            "item": {
                "topic": "Photosynthesis",
                "source": "verified_research",
                "summary": (
                    "Photosynthesis is the process in which green plants use "
                    "sunlight to make sugars from water and carbon dioxide."
                ),
                "purpose": "It stores light energy as chemical energy.",
                "example": "Green leaves carry out photosynthesis.",
                "when_to_use": "This explains how plants make food.",
                "cautions": "The rate depends on available light and water.",
            },
        }
        intent, answer = self.brain.process("what is photosynthesis:online")
        self.assertEqual(intent, "question")
        self.assertIn("Photosynthesis", answer)
        self.assertIn("sunlight", answer)
        self.assertIn("verified local knowledge", answer)

    def test_question_never_returns_an_empty_answer_after_all_local_and_web_misses(self):
        self.brain.auto_research = False
        self.brain._find_local_wikipedia_answer = Mock(return_value=None)
        intent, answer = self.brain.process("what is an unknown invented topic")
        self.assertEqual(intent, "question")
        self.assertTrue(answer.strip())
        self.assertIn("could not find enough reliable information", answer)

    def test_local_fallback_generates_generic_entity_type_variant(self):
        self.assertIn(
            "iron man",
            JARVISBrain._local_wikipedia_query_variants("iron man movie"),
        )


    def test_single_provider_relevant_finding_is_not_rejected_for_lack_of_second_provider(self):
        from types import SimpleNamespace
        finding = SimpleNamespace(
            kind="fact",
            text="Iron Man is a superhero movie about Tony Stark and his technology.",
            term="", definition="", source_urls=("https://example.com/iron-man",),
            canonical_urls=("https://example.com/iron-man",), sections=(),
            source_page_count=1,
        )
        ingestion = SimpleNamespace(
            extraction=SimpleNamespace(title="Iron Man", text=""),
            document_id=1,
        )
        source = SimpleNamespace(
            query="Iron Man movie", title="Iron Man", url="https://example.com/iron-man",
            provider="google", ingestion_result=ingestion, error="",
        )
        synthesis = SimpleNamespace(
            overview="One page was processed.", findings=(), conflicts=(),
            verification_counts=(), limitations=(), evidence_findings=(finding,),
            omitted_evidence_count=0,
        )
        report = SimpleNamespace(
            plan=SimpleNamespace(
                strategy="single_question", questions=("Iron Man movie",),
                research_dimensions=(), coverage_goals=(),
            ),
            sources=(source,), search_errors=(), rejected_results=(),
            queries_attempted=1, search_result_count=1, pages_attempted=1,
            ingested_count=1, failed_count=0,
            analysis=SimpleNamespace(
                candidate_count=1, unique_claim_count=1,
                repeated_claims=(), contradictions=(),
            ),
            synthesis=synthesis, verification_results=(),
        )
        engine = Mock()
        engine.search_manager.connectors = ()
        engine.research.return_value = report
        self.brain.research_engine = engine
        self.brain._find_local_wikipedia_answer = Mock(return_value=None)
        self.brain.progress_callback = Mock()
        answer = self.brain._run_deep_research(
            "Iron Man movie", concise=True, answer_mode="normal"
        )
        self.assertIn(finding.text, answer)
        self.assertIn("https://example.com/iron-man", answer)
        self.assertEqual(self.brain.last_answer_crosscheck, "local_unavailable")
        self.assertEqual(self.brain.last_provisional_answer, answer)
        self.brain.progress_callback.assert_any_call(
            "__JARVIS_PROVISIONAL_ANSWER__\n" + answer
        )
        self.assertEqual(
            self.brain.progress_callback.call_args_list[-1].args[0],
            "__JARVIS_PROVISIONAL_ANSWER__\n" + answer,
        )

    def test_single_provider_answer_is_kept_when_local_crosscheck_disagrees(self):
        from types import SimpleNamespace
        self.brain._find_local_wikipedia_answer = Mock(return_value=(
            "From the local database: A different statement about the topic."
        ))
        report = SimpleNamespace(sources=(SimpleNamespace(
            provider="google", ingestion_result=object()
        ),))
        online = "Online research answer: The Moon orbits Earth once every month."
        result = self.brain._crosscheck_single_provider_answer(
            "moon orbit", online, report
        )
        self.assertEqual(result, online)
        self.assertEqual(self.brain.last_answer_crosscheck, "provider_only")

    def test_single_provider_answer_records_local_match_silently(self):
        from types import SimpleNamespace
        sentence = "The Moon orbits Earth once every month and follows a stable path."
        self.brain._find_local_wikipedia_answer = Mock(return_value=sentence)
        report = SimpleNamespace(sources=(SimpleNamespace(
            provider="bing", ingestion_result=object()
        ),))
        online = "Online research answer: " + sentence
        result = self.brain._crosscheck_single_provider_answer(
            "moon orbit", online, report
        )
        self.assertEqual(result, online)
        self.assertEqual(self.brain.last_answer_crosscheck, "matched")

    def test_open_colon_number_syntax_opens_selected_result(self):
        self.brain._open_search_result = Mock(return_value=(
            "opened_page", "Selected result opened."
        ))
        intent, answer = self.brain.process("open:1")
        self.assertEqual((intent, answer), ("opened_page", "Selected result opened."))
        self.brain._open_search_result.assert_called_once_with(1)

    def test_calculator_handles_basic_arithmetic_without_web(self):
        for query in (
            "what is 2+3", "2+3", "what will we 4+6",
            "what will we four plus six", "what is 4 times 3",
        ):
            with self.subTest(query=query):
                intent, answer = self.brain.process(query)
                self.assertEqual(intent, "calculation")
                expected = "12" if query == "what is 4 times 3" else (
                    "10" if "4+6" in query or "four plus six" in query else "5"
                )
                self.assertEqual(answer, expected)
                self.brain.retrieval.retrieve.assert_not_called()

    def test_generic_we_question_is_not_misclassified_as_personal(self):
        self.assertFalse(self.brain._is_personal_query("why do we need water"))
        self.assertFalse(self.brain._is_personal_query("what will we 4+6"))
        self.assertTrue(self.brain._is_personal_query("what did we discuss about my project"))

    def test_online_mode_bypasses_all_local_search(self):
        self.brain._run_deep_research = Mock(return_value="Direct web answer")
        self.brain.wikipedia.search = Mock()
        intent, answer = self.brain.process("What is photosynthesis :online")
        self.assertEqual(intent, "question")
        self.assertEqual(answer, "Direct web answer")
        self.brain.retrieval.retrieve.assert_not_called()
        self.brain.wikipedia.search.assert_not_called()
        self.brain.rag.build_context.assert_not_called()
        self.brain._run_deep_research.assert_called_once_with(
            "What is photosynthesis", concise=True, answer_mode="normal"
        )

    def test_online_closure_query_uses_recent_programming_context(self):
        self.brain.last_topic = "Closure (computer programming)"
        self.brain._run_deep_research = Mock(return_value="Online programming answer")
        intent, answer = self.brain.process("what is closure:online:long")
        self.assertEqual(intent, "question")
        self.brain._run_deep_research.assert_called_once_with(
            "Closure (computer programming)", concise=True, answer_mode="long"
        )

    def test_online_mode_never_sends_personal_query_to_web(self):
        self.brain._run_deep_research = Mock()
        intent, answer = self.brain.process("What is my project :online")
        self.assertEqual(intent, "question")
        self.assertIn("will not send personal information", answer)
        self.brain._run_deep_research.assert_not_called()
        self.brain.retrieval.retrieve.assert_not_called()

    def test_deep_mode_is_passed_to_local_wikipedia_answer(self):
        from types import SimpleNamespace
        article = SimpleNamespace(
            title="JavaScript Closures",
            body="Closures remember their lexical environment.",
            score=1.0,
        )
        self.brain.wikipedia.search = Mock(return_value=[article])
        self.brain.wikipedia.answer = Mock(return_value="A 70 to 80 word answer.")
        intent, answer = self.brain.process("closures in JavaScript :deep")
        self.assertEqual(intent, "question")
        self.brain.wikipedia.answer.assert_called_once_with(
            article, "closures in javascript", answer_mode="deep"
        )

    def test_long_mode_uses_web_when_builtin_knowledge_is_too_short(self):
        self.brain.auto_research = True
        self.brain.retrieval.retrieve.return_value = {
            "source": "knowledge",
            "item": {
                "topic": "JavaScript Closures",
                "summary": "A closure remembers its lexical environment.",
                "purpose": "",
                "example": "",
                "when_to_use": "",
                "cautions": "",
                "source": "verified_research",
            },
            "score": 1.0,
        }
        self.brain.wikipedia.search = Mock(return_value=[])
        self.brain._run_deep_research = Mock(return_value="A complete long answer")
        intent, answer = self.brain.process("Explain JavaScript closures :long")
        self.assertEqual(intent, "explain")
        self.assertEqual(answer, "A complete long answer")
        self.brain._run_deep_research.assert_called_once_with(
            "JavaScript closures", concise=True, answer_mode="long"
        )

    def test_long_mode_uses_web_when_local_article_is_too_short(self):
        from types import SimpleNamespace
        article = SimpleNamespace(
            title="JavaScript Closures",
            body="A closure is a function with access to its lexical environment.",
            score=1.0,
        )
        self.brain.auto_research = True
        self.brain.wikipedia.search = Mock(return_value=[article])
        self.brain.wikipedia.answer = Mock(return_value="Too short local answer")
        self.brain._run_deep_research = Mock(return_value="A complete 110-word answer")
        intent, answer = self.brain.process("closures in js :long")
        self.assertEqual(intent, "question")
        self.assertEqual(answer, "A complete 110-word answer")
        self.brain.wikipedia.answer.assert_not_called()
        self.brain._run_deep_research.assert_called_once_with(
            "closures in js", concise=True, answer_mode="long"
        )

    def test_auto_research_uses_web_after_local_sources_miss(self):
        self.brain.auto_research = True
        self.brain._run_deep_research = Mock(return_value="Online research answer")
        self.brain.wikipedia.search = Mock(return_value=[])
        self.brain._research_response = Mock(return_value=None)
        self.brain.retrieval.retrieve.return_value = None

        intent, answer = self.brain.process("What is photosynthesis?")

        self.assertEqual(intent, "question")
        self.assertEqual(answer, "Online research answer")
        self.brain.retrieval.retrieve.assert_called_once_with("photosynthesis", include_stack=False)
        self.brain.wikipedia.search.assert_called_once_with("photosynthesis")
        self.brain._research_response.assert_called_once_with("photosynthesis", "normal", include_stack=False)
        self.brain._run_deep_research.assert_called_once_with(
            "What is photosynthesis?", concise=True, answer_mode="normal"
        )

    def test_auto_research_does_not_override_strong_local_knowledge(self):
        self.brain.auto_research = True
        self.brain.retrieval.retrieve.return_value = {
            "source": "knowledge",
            "item": {
                "topic": "CSS flexbox",
                "summary": "Flexbox is a CSS layout model for arranging items in one dimension.",
                "purpose": "It aligns and distributes space among items.",
                "syntax": "display: flex;",
                "example": "Use display: flex on a container.",
                "when_to_use": "Use it for one-dimensional layouts.",
                "cautions": "Understand the main axis and cross axis.",
                "source": "verified_research",
            },
            "score": 1.0,
        }
        self.brain._run_deep_research = Mock(return_value="Should not run")
        self.brain.wikipedia.search = Mock(return_value=[])
        intent, answer = self.brain.process("What is CSS flexbox?")
        self.assertEqual(intent, "question")
        self.assertIn("Flexbox is a CSS layout model", answer)
        self.brain._run_deep_research.assert_not_called()
        self.brain.wikipedia.search.assert_not_called()

    def test_complex_auto_question_requests_a_formatted_research_report(self):
        self.brain.auto_research = True
        self.brain._run_deep_research = Mock(return_value="Formatted research report")

        query = (
            "Compare the impact, advantages, disadvantages, challenges, "
            "and future applications of artificial intelligence in education"
        )
        intent, answer = self.brain.process(query)

        self.assertEqual(intent, "question")
        self.assertEqual(answer, "Formatted research report")
        self.brain._run_deep_research.assert_called_once_with(
            "Compare the impact, advantages, disadvantages, challenges, and future applications of artificial intelligence in education",
            concise=False,
            answer_mode="normal",
        )

    def test_comparison_prompt_keeps_comparison_intent_for_research_planner(self):
        self.brain.auto_research = True
        self.brain._run_deep_research = Mock(return_value="Formatted comparison report")

        intent, answer = self.brain.process("Compare Python and Java")

        self.assertEqual(intent, "question")
        self.assertEqual(answer, "Formatted comparison report")
        self.brain._run_deep_research.assert_called_once_with(
            "Compare Python and Java",
            concise=False,
            answer_mode="normal",
        )

    def test_radical_is_researched_without_topic_specific_guessing(self):
        self.brain.auto_research = True
        self.brain._run_deep_research = Mock(return_value="Search results for: radical")
        self.brain.wikipedia.search = Mock(return_value=[])

        intent, answer = self.brain.process("What is radical?")

        self.assertEqual(intent, "question")
        self.assertEqual(answer, "Search results for: radical")
        self.brain._run_deep_research.assert_called_once()

    def test_raw_online_query_is_sent_to_search_without_preselected_meaning(self):
        self.brain.auto_research = True
        self.brain._run_deep_research = Mock(return_value="Search results for: raw")
        self.brain.wikipedia.search = Mock()

        intent, answer = self.brain.process("raw:online")

        self.assertEqual(intent, "question")
        self.assertEqual(answer, "Search results for: raw")
        self.brain._run_deep_research.assert_called_once_with(
            "raw", concise=True, answer_mode="normal"
        )

    def test_nasa_tv_is_not_used_as_the_answer_to_nasa(self):
        from types import SimpleNamespace
        self.brain.wikipedia.search = Mock(return_value=[
            SimpleNamespace(
                title="NASA TV",
                body="NASA TV is a television service.",
                score=1.0,
            )
        ])

        intent, answer = self.brain.process("What is NASA?")

        self.assertEqual(intent, "question")
        self.assertNotIn("NASA TV", answer)

    def test_python_is_searched_without_a_topic_specific_clarification(self):
        from types import SimpleNamespace
        self.brain.auto_research = True
        self.brain.wikipedia.search = Mock(return_value=[
            SimpleNamespace(title="Green tree python", body="A snake.", score=1.0)
        ])
        self.brain._run_deep_research = Mock(return_value="Search results for: python")
        intent, answer = self.brain.process("python")
        self.assertEqual(intent, "question")
        self.assertEqual(answer, "Search results for: python")
        self.brain._run_deep_research.assert_called_once()

    def test_creator_intent_does_not_capture_unrelated_people_questions(self):
        from core.decision import decide
        self.assertEqual(decide("who is Shivam Kumar")[0], "creator")
        self.assertEqual(decide("who is Shivam Kumar's brother")[0], "question")

    def test_thanks_and_creator_questions_are_conversation(self):
        for query, expected in (
            ("thank you", "gratitude"),
            ("thanks a lot", "gratitude"),
            ("thank jarvis", "gratitude"),
            ("who is Shivam Kumar", "creator"),
        ):
            with self.subTest(query=query):
                intent, _answer = self.brain.process(query)
                self.assertEqual(intent, expected)
                self.brain.rag.build_context.assert_not_called()

    def test_brain_exposes_decision_engine(self):
        result = self.brain.compare_alternatives(
            [
                DecisionAlternative("A", {"quality": 9}),
                DecisionAlternative("B", {"quality": 6}),
            ],
            [DecisionCriterion("quality")],
        )
        self.assertEqual(result.winner, "A")

    def test_explicit_research_command_accepts_length_mode(self):
        self.brain._run_deep_research = Mock(return_value="Extractive deep summary")
        intent, answer = self.brain.process("research closures in js :deep")
        self.assertEqual(intent, "research")
        self.assertEqual(answer, "Extractive deep summary")
        self.brain._run_deep_research.assert_called_once_with(
            "closures in js", concise=True, answer_mode="deep"
        )


    def test_unrecognized_gibberish_never_enters_web_or_local_search(self):
        self.brain._run_deep_research = Mock()
        self.brain.retrieval.retrieve = Mock()
        self.brain.wikipedia.search = Mock()
        intent, answer = self.brain.process("jsjjs")
        self.assertEqual(intent, "clarification")
        self.assertIn("check the spelling", answer)
        self.brain._run_deep_research.assert_not_called()
        self.brain.retrieval.retrieve.assert_not_called()
        self.brain.wikipedia.search.assert_not_called()

    def test_positive_feedback_never_enters_local_search(self):
        for message in ("great work", "excellent", "good job", "nice work", "you worked well"):
            with self.subTest(message=message):
                intent, _answer = self.brain.process(message)
                self.assertEqual(intent, "positive_feedback")
                self.brain.retrieval.retrieve.assert_not_called()
                self.brain.rag.build_context.assert_not_called()

    def test_spelling_is_corrected_before_routing(self):
        self.brain.wikipedia.search = Mock(return_value=[])
        self.brain._run_deep_research = Mock(return_value="Corrected online answer")
        intent, answer = self.brain.process("what is photosynthesia :online")
        self.assertEqual(intent, "question")
        self.assertEqual(answer, "Corrected online answer")
        self.brain._run_deep_research.assert_called_once_with(
            "what is photosynthesis", concise=True, answer_mode="normal"
        )

    def test_full_form_question_does_not_retrieve_generic_full_form_document(self):
        self.brain.wikipedia.search = Mock()
        self.brain._research_response = Mock()
        self.brain.auto_research = True
        self.brain._run_deep_research = Mock(return_value="ISI search result")
        intent, answer = self.brain.process("full form of isi")
        self.assertEqual(intent, "question")
        self.brain.wikipedia.search.assert_not_called()
        self.brain._research_response.assert_not_called()
        self.brain._run_deep_research.assert_called_once_with(
            "full form of isi", concise=True, answer_mode="normal"
        )

    def test_gemini_query_uses_generic_search_instead_of_brand_specific_answer(self):
        self.brain.auto_research = True
        self.brain.wikipedia.search = Mock(return_value=[])
        self.brain._run_deep_research = Mock(return_value="Search results for: Gemini")
        intent, answer = self.brain.process("what do you mean by gemini")
        self.assertEqual(intent, "question")
        self.assertEqual(answer, "Search results for: Gemini")
        self.brain._run_deep_research.assert_called_once()

    def test_online_mode_still_bypasses_ambiguous_topic_prompt(self):
        self.brain._run_deep_research = Mock(return_value="Online Gemini result")
        intent, answer = self.brain.process("what is Gemini :online")
        self.assertEqual(answer, "Online Gemini result")
        self.brain._run_deep_research.assert_called_once_with(
            "what is Gemini", concise=True, answer_mode="normal"
        )

    def stop_patches(self):
        for p in reversed(self.patches):
            p.stop()

    def test_search_command_displays_numbered_results_and_source_urls(self):
        from types import SimpleNamespace
        result = SimpleNamespace(
            title="Photosynthesis - Overview",
            snippet="Photosynthesis converts light energy into chemical energy.",
            url="https://example.com/photosynthesis",
            source="google", relevance_score=0.91, source_type="general web domain",
            source_signals=("HTTPS transport",),
        )
        self.brain.research_engine = Mock()
        self.brain.research_engine.search.return_value = SimpleNamespace(
            query="photosynthesis", results=(result,), errors=(),
            rejected_results=(), queries_attempted=1, search_result_count=1,
        )
        intent, answer = self.brain.process("search photosynthesis")
        self.assertEqual(intent, "search_results")
        self.assertIn("1. Photosynthesis - Overview", answer)
        self.assertIn("https://example.com/photosynthesis", answer)
        self.assertIn("Source: google", answer)

    def test_index_status_and_refresh_commands_are_available(self):
        from intelligence.research_engine import IndexRefreshReport
        self.brain.document_store.count_documents.return_value = 4
        self.brain.document_store.count_chunks.return_value = 12
        self.brain.document_store.find_stale_documents.return_value = [{"id": 1}]
        intent, answer = self.brain.process("index status")
        self.assertEqual(intent, "index_status")
        self.assertIn("Documents: 4", answer)

        self.brain.research_engine = Mock()
        self.brain.research_engine.refresh_stale_documents.return_value = IndexRefreshReport(
            requested=1, refreshed=1, unchanged_or_skipped=0, errors=(),
        )
        intent, answer = self.brain.process("refresh index")
        self.assertEqual(intent, "index_refreshed")
        self.assertIn("Pages refreshed: 1", answer)

    def test_bare_jarvis_is_a_presence_check_not_a_search(self):
        self.brain._run_deep_research = Mock()
        self.brain.research_engine = Mock()
        intent, answer = self.brain.process("jarvis")
        self.assertEqual(intent, "casual")
        self.assertEqual(answer, "Fallback response")
        self.brain._run_deep_research.assert_not_called()
        self.brain.research_engine.research.assert_not_called()
        self.brain.retrieval.retrieve.assert_not_called()

    def test_greeting_with_jarvis_never_starts_research_or_rag(self):
        for message in ("hello jarvis", "hello hello", "good afternoon", "good night", "good moring", "hello jarvis good evening"):
            with self.subTest(message=message):
                self.brain.research_engine = Mock()
                intent, answer = self.brain.process(message)
                self.assertEqual(intent, "greeting")
                expected = {
                    "good afternoon": "good afternoon", "good night": "good night",
                    "good moring": "good morning", "hello jarvis good evening": "good evening",
                    "hello jarvis": "hello",
                }.get(message, "hello hello" if message == "hello hello" else "hello")
                self.brain.conversation.respond.assert_called_with(intent, expected, self.brain.memory)
                self.brain.rag.build_context.assert_not_called()
                self.brain.research_engine.research.assert_not_called()



    def test_capital_question_is_marked_for_online_research(self):
        self.assertTrue(self.brain._needs_fresh_research("capital of India"))
        self.assertTrue(self.brain._needs_fresh_research("highest building in the world"))

    def test_python_definition_uses_general_search_instead_of_static_disambiguation(self):
        self.brain.auto_research = True
        self.brain._run_deep_research = Mock(return_value="Search results for: python")
        intent, answer = self.brain.process("what is python")
        self.assertEqual(intent, "question")
        self.assertEqual(answer, "Search results for: python")
        self.brain._run_deep_research.assert_called_once()
        self.brain.rag.build_context.assert_called_once_with(
            "python", include_stack=False
        )

    def test_greeting_with_name_does_not_trigger_web_research(self):
        self.brain.research_engine = Mock()
        intent, _answer = self.brain.process("hello fransis")
        self.assertEqual(intent, "greeting")
        self.brain.research_engine.research.assert_not_called()
        self.brain.rag.build_context.assert_not_called()

    def test_casual_conversation_never_starts_research(self):
        for message in ("what's up", "hello what's up"):
            with self.subTest(message=message):
                self.brain.research_engine = Mock()
                intent, answer = self.brain.process(message)
                self.assertEqual(intent, "casual")
                self.brain.conversation.respond.assert_called_with(
                    intent, None, self.brain.memory
                )
                self.brain.rag.build_context.assert_not_called()
                self.brain.research_engine.research.assert_not_called()


    def test_local_wikipedia_precedes_stored_research_rag(self):
        from types import SimpleNamespace
        self.brain.wikipedia.search = Mock(return_value=[
            SimpleNamespace(title="Photosynthesis", body="Plants make food using sunlight.", score=1.0)
        ])
        self.brain.wikipedia._terms = Mock(return_value=["photosynthesis"])
        self.brain.wikipedia.answer = Mock(return_value="Photosynthesis is how plants make food using sunlight.")
        self.brain.rag.build_context.return_value = {
            "result_count": 1,
            "context": "Unrelated old research",
            "sources": [{"source": "document", "title": "Old page", "source_url": "https://example.com"}],
        }
        intent, answer = self.brain.process("What is photosynthesis?")
        self.assertEqual(intent, "question")
        self.assertIn("make food using sunlight", answer)
        self.brain.rag.build_context.assert_not_called()

    def test_recall_uses_extracted_topic(self):
        intent, answer = self.brain.process("Recall CSS")
        self.brain.retrieval.retrieve.assert_called_once_with("CSS", include_stack=True)
        self.assertEqual(intent, "question")

    def test_knowledge_question_uses_topic(self):
        intent, answer = self.brain.process(
            "What do you know about Python?"
        )
        self.brain.retrieval.retrieve.assert_called_once_with("Python", include_stack=False)
        self.assertEqual(intent, "question")

    def test_explain_more_uses_last_topic(self):
        self.brain.last_topic = "HTML div tag"
        intent, answer = self.brain.process("Explain more")
        self.brain.retrieval.retrieve.assert_called_once_with(
            "HTML div tag", include_stack=False
        )
        self.assertEqual(intent, "explain")


    def test_question_uses_rag_when_offline_retrieval_misses(self):
        evidence = Mock(
            text="Python variables store values.",
            source="https://example.com/python",
        )
        self.brain.reasoning.reason_with_rag.return_value = Mock(
            relevant_evidence=(evidence,),
            text="Relevant information is available.",
            uncertainty="high",
            rationale="Retrieved evidence is unverified.",
        )
        self.brain.rag.build_context.return_value = {
            "result_count": 1,
            "context": "Python variables store values that a program can use while it runs.",
            "passages": [{"text": "Python variables store values that a program can use while it runs.", "title": "Python Guide"}],
            "sources": [{
                "source": "document",
                "title": "Python Guide",
                "source_url": "https://example.com/python",
            }],
        }

        intent, answer = self.brain.process(
            "What do you know about Python?"
        )

        self.brain.rag.build_context.assert_called_once_with("Python", include_stack=False)
        self.assertEqual(intent, "question")
        self.assertIn("not yet been independently verified", answer)
        self.assertIn("https://example.com/python", answer)
        self.assertIn("Python variables store values", answer)
        self.assertNotIn("Reasoning conclusion:", answer)
        self.brain.reasoning.reason_with_rag.assert_not_called()

    def test_explain_uses_rag_when_offline_retrieval_misses(self):
        evidence = Mock(
            text="Python is a programming language.",
            source="https://example.com/python",
        )
        self.brain.reasoning.reason_with_rag.return_value = Mock(
            relevant_evidence=(evidence,),
            text="Relevant information is available.",
            uncertainty="high",
            rationale="Retrieved evidence is unverified.",
        )
        self.brain.rag.build_context.return_value = {
            "result_count": 1,
            "context": "Python is a programming language.",
            "passages": [{"text": "Python is a programming language.", "title": "Python Guide"}],
            "sources": [{
                "source": "document",
                "title": "Python Guide",
                "source_url": "https://example.com/python",
            }],
        }
        intent, answer = self.brain.process("Explain Python")
        self.brain.rag.build_context.assert_called_once_with("Python", include_stack=False)
        self.assertEqual(intent, "explain")
        self.assertIn("Python Guide", answer)
        self.assertIn("not yet been independently verified", answer)
        self.assertIn("Python is a programming language", answer)
        self.assertNotIn("Reasoning conclusion:", answer)
        self.brain.reasoning.reason_with_rag.assert_not_called()

    def test_research_response_keeps_legacy_document_passages_without_source_field(self):
        self.brain.rag.build_context.return_value = {
            "result_count": 1,
            "context": "Asexual reproduction involves one parent.",
            "passages": [{
                "text": "Asexual reproduction is a form of reproduction involving one parent and no fusion of gametes.",
                "title": "Asexual reproduction - Wikipedia",
                "section_title": "Introduction",
            }],
            "sources": [{
                "source": "document",
                "title": "Asexual reproduction - Wikipedia",
                "source_url": "https://example.com/asexual-reproduction",
            }],
        }
        answer = self.brain._research_response("asexual reproduction")
        self.assertIsNotNone(answer)
        self.assertIn("Asexual reproduction", answer)
        self.assertIn("one parent", answer)

    def test_research_response_rejects_sexual_document_for_asexual_query(self):
        self.brain.rag.build_context.return_value = {
            "result_count": 1,
            "context": "Sexual reproduction occurs when sperm fertilizes an egg.",
            "passages": [{
                "source": "document",
                "text": "Sexual reproduction occurs when sperm fertilizes an egg.",
                "title": "Sexual reproduction - Wikipedia",
                "section_title": "Introduction",
            }],
            "sources": [{
                "source": "document",
                "title": "Sexual reproduction - Wikipedia",
                "source_url": "https://example.com/sexual-reproduction",
            }],
        }
        self.assertIsNone(self.brain._research_response("asexual reproduction"))

    def test_asexual_reproduction_typo_routes_to_the_correct_local_topic(self):
        from types import SimpleNamespace
        article = SimpleNamespace(
            title="Asexual reproduction",
            body="Asexual reproduction involves one parent and no fusion of gametes.",
            score=1.0,
        )
        self.brain.wikipedia.search = Mock(return_value=[article])
        self.brain.wikipedia.answer = Mock(
            return_value="Asexual reproduction involves one parent."
        )
        intent, answer = self.brain.process("what is asexual reprofuction")
        self.assertEqual(intent, "question")
        self.assertIn("Asexual reproduction", answer)
        self.brain.wikipedia.search.assert_called_once_with("asexual reproduction")
        self.brain.wikipedia.answer.assert_called_once()

    def test_asexual_query_never_uses_a_sexual_reproduction_local_title(self):
        from types import SimpleNamespace
        article = SimpleNamespace(
            title="Sexual reproduction",
            body="Sexual reproduction occurs when sperm fertilizes an egg.",
            score=1.0,
        )
        self.brain.wikipedia.search = Mock(return_value=[article])
        self.brain.wikipedia.answer = Mock(return_value="Wrong sexual answer")
        self.brain._research_response = Mock(return_value=None)
        intent, answer = self.brain.process("what is asexual reproduction")
        self.assertEqual(intent, "question")
        self.brain.wikipedia.answer.assert_not_called()
        self.assertNotEqual(answer, "Wrong sexual answer")

    def test_rag_response_labels_each_source_correctly(self):
        self.brain.rag.build_context.return_value = {
            "result_count": 3,
            "context": "Python variables are named storage locations used by programs. They can hold values that change during execution.",
            "passages": [{"text": "Python variables are named storage locations used by programs. They can hold values that change during execution.", "title": "Python Guide"}],
            "sources": [
                {"source": "document", "title": "Python Guide",
                 "source_url": "https://example.com/python"},
                {"source": "knowledge", "topic": "HTML div tag"},
                {"source": "stack", "topic": "Personal project"},
            ],
        }
        answer = self.brain._research_response("Python")
        self.assertIn("Research document (not yet been independently verified)", answer)
        self.assertNotIn("Knowledge Base: HTML div tag", answer)
        self.assertNotIn("Stack Memory: Personal project", answer)
        self.assertNotIn("Source 1", answer)

    def test_user_taught_stack_note_does_not_override_public_question(self):
        self.brain.retrieval.retrieve.return_value = {
            "source": "stack",
            "item": {
                "topic": "Python",
                "content": "My personal Python project.",
            },
            "score": 1.0,
        }

        intent, answer = self.brain.process(
            "What do you know about Python?"
        )

        self.brain.retrieval.retrieve.assert_called_once_with(
            "Python", include_stack=False
        )
        self.brain.rag.build_context.assert_called_once()
        self.assertEqual(intent, "question")
        self.assertNotIn("My personal Python project", answer)

    def test_explicit_recall_can_use_stack_memory(self):
        self.brain.retrieval.retrieve.return_value = {
            "source": "stack",
            "item": {
                "topic": "CSS",
                "content": "My saved CSS project note.",
            },
            "score": 1.0,
        }
        intent, answer = self.brain.process("Recall CSS")
        self.brain.retrieval.retrieve.assert_called_once_with(
            "CSS", include_stack=True
        )
        self.assertIn("My saved CSS project note", answer)



    def test_automatic_web_answer_does_not_append_duplicate_rag_reasoning(self):
        self.brain.auto_research = True
        self.brain.wikipedia.search = Mock(return_value=[])
        self.brain._run_deep_research = Mock(return_value="Consensus answer: 5")
        self.brain._reasoning_response = Mock(return_value="Noisy unrelated evidence")
        intent, answer = self.brain.process("What is an obscure current topic?")
        self.assertEqual(intent, "question")
        self.assertEqual(answer, "Consensus answer: 5")
        self.brain._reasoning_response.assert_not_called()

    def _research_report_with_evidence(self, findings):
        from types import SimpleNamespace
        return SimpleNamespace(
            clarification="",
            plan=SimpleNamespace(
                strategy="single_question", questions=("question",),
                research_dimensions=(), coverage_goals=(),
            ),
            queries_attempted=1, search_result_count=len(findings),
            pages_attempted=len(findings), ingested_count=len(findings),
            analysis=SimpleNamespace(
                candidate_count=len(findings), unique_claim_count=len(findings),
                repeated_claims=(), contradictions=(),
            ),
            synthesis=SimpleNamespace(
                overview="Evidence extracted.", findings=(), conflicts=(),
                verification_counts=(), limitations=(),
                evidence_findings=tuple(findings), omitted_evidence_count=0,
            ),
            sources=(), search_errors=(), rejected_results=(),
        )

    def test_definition_question_rejects_incidental_single_source_statement(self):
        from types import SimpleNamespace
        finding = SimpleNamespace(
            kind="key_statement", term="",
            text="Embedded within the stroma are stacks of thylakoids, which are the site of photosynthesis.",
            sections=(), source_urls=("https://example.com/photosynthesis",),
            canonical_urls=("https://example.com/photosynthesis",),
            source_page_count=1,
        )
        self.brain.research_engine = Mock(
            research=Mock(return_value=self._research_report_with_evidence([finding]))
        )
        answer = self.brain._run_deep_research(
            "What is photosynthesis?", concise=True
        )
        self.assertIn("clear, directly relevant definition", answer)
        self.assertNotIn("Embedded within the stroma", answer)

    def test_definition_question_returns_direct_definition_evidence(self):
        from types import SimpleNamespace
        finding = SimpleNamespace(
            kind="definition", term="Photosynthesis",
            text="Photosynthesis is the process by which green plants convert light energy into chemical energy.",
            sections=(("Introduction", ("Overview", "Introduction")),),
            source_urls=("https://example.com/photosynthesis",),
            canonical_urls=("https://example.com/photosynthesis",),
            source_page_count=1,
        )
        self.brain.research_engine = Mock(
            research=Mock(return_value=self._research_report_with_evidence([finding]))
        )
        answer = self.brain._run_deep_research(
            "What is photosynthesis?", concise=True
        )
        self.assertIn("Online research answer", answer)
        self.assertIn("Photosynthesis is the process", answer)

    def test_concise_research_uses_majority_equivalent_answer(self):
        from types import SimpleNamespace
        urls = [
            "https://a.example/answer",
            "https://b.example/answer",
            "https://c.example/answer",
            "https://d.example/answer",
            "https://e.example/answer",
        ]
        findings = tuple(
            SimpleNamespace(
                kind="evidence", term="", definition="", text=value,
                source_urls=(url,), canonical_urls=(url,), sections=(),
            )
            for value, url in zip(("5", "five", "V", "7", "seven"), urls)
        )
        report = SimpleNamespace(
            plan=SimpleNamespace(strategy="single_question", questions=("What is 2+3?",), research_dimensions=(), coverage_goals=()),
            sources=(), search_errors=(), rejected_results=(), queries_attempted=1,
            search_result_count=5, pages_attempted=5, ingested_count=5,
            analysis=SimpleNamespace(candidate_count=0, unique_claim_count=0, repeated_claims=(), contradictions=()),
            synthesis=SimpleNamespace(
                overview="Processed five pages.", findings=(), conflicts=(),
                verification_counts=(), limitations=(), evidence_findings=findings,
                omitted_evidence_count=0,
            ),
        )
        engine = Mock()
        engine.research.return_value = report
        self.brain.research_engine = engine
        answer = self.brain._run_deep_research("What is 2+3?", concise=True)
        self.assertIn("Online research answer", answer)
        self.assertIn("Cross-site support", answer)
        self.assertIn("https://a.example/answer", answer)
        self.assertNotIn("Agreement:", answer)
        self.assertNotIn("distinct source domains", answer)
        self.assertIn("5", answer)
        self.assertNotIn("7", answer)

    def test_explicit_research_command_uses_injected_engine(self):
        engine = Mock()
        engine.research.return_value = Mock(
            plan=Mock(strategy="single_question", questions=("What is Python?",)),
            sources=(),
            search_errors=(),
            rejected_results=(),
            searched_count=0,
            ingested_count=0,
        )
        self.brain.research_engine = engine

        intent, answer = self.brain.process("research What is Python?")

        engine.research.assert_called_once_with("What is Python?")
        self.assertEqual(intent, "research")
        self.assertIn("single_question", answer)

    def test_deep_research_report_includes_analysis(self):
        engine = Mock()
        engine.research.return_value = Mock(
            plan=Mock(
                strategy="broad_research",
                questions=("Research Python",),
                research_dimensions=(
                    "background and context",
                    "working principles",
                ),
                coverage_goals=(
                    "Establish background and context",
                    "Understand how the subject works",
                ),
            ),
            sources=(),
            search_errors=(),
            rejected_results=(),
            queries_attempted=1,
            search_result_count=2,
            pages_attempted=2,
            ingested_count=2,
            synthesis=Mock(
                overview="Processed 2 documents.",
                findings=(
                    ("Python stores values.", 2, "unknown"),
                ),
                conflicts=(
                    (
                        "Python is interpreted.",
                        "Python is not interpreted.",
                        "Explicit negation differs.",
                        "unknown",
                    ),
                ),
                verification_counts=(
                    ("INSUFFICIENT_EVIDENCE", 2),
                    ("SUPPORTED", 1),
                ),
                limitations=(
                    "Source independence is unknown.",
                    "Search coverage is not exhaustive.",
                ),
                evidence_findings=(
                    Mock(
                        kind="definition",
                        term="Python",
                        text="Python is a programming language.",
                        sections=(
                            (
                                "Introduction",
                                ("Overview", "Introduction"),
                            ),
                        ),
                        source_urls=(
                            "https://a.example/python",
                        ),
                        source_page_count=1,
                    ),
                ),
                omitted_evidence_count=0,
            ),
            analysis=Mock(
                candidate_count=4,
                unique_claim_count=3,
                repeated_claims=(
                    Mock(
                        text="Python is a programming language.",
                        source_page_count=2,
                        source_independence="unknown",
                        source_urls=(
                            "https://a.example/python",
                            "https://b.example/python",
                        ),
                    ),
                ),
                contradictions=(
                    Mock(
                        first_claim="Python is interpreted.",
                        second_claim="Python is not interpreted.",
                        first_source_urls=(
                            "https://a.example/python",
                        ),
                        second_source_urls=(
                            "https://b.example/python",
                        ),
                        rationale="Explicit negation differs.",
                        source_independence="unknown",
                    ),
                ),
            ),
        )
        self.brain.research_engine = engine

        answer = self.brain._run_deep_research(
            "What is Python?"
        )

        self.assertIn("Research dimensions:", answer)
        self.assertIn("background and context", answer)
        self.assertIn("Coverage goals:", answer)
        self.assertIn("Establish background and context", answer)
        self.assertIn("Evidence candidates extracted: 4", answer)
        self.assertIn("Unique exact claims: 3", answer)
        self.assertIn("Claims repeated across pages: 1", answer)
        self.assertIn(
            "source independence: unknown", answer
        )
        self.assertIn("https://a.example/python", answer)
        self.assertIn(
            "Potential contradictions detected: 1", answer
        )
        self.assertIn("Python is not interpreted.", answer)
        self.assertIn("Explicit negation differs.", answer)
        self.assertIn("https://b.example/python", answer)
        self.assertIn("Source independence: unknown", answer)
        self.assertIn("Potential conflict (not verified)", answer)
        self.assertIn("Research synthesis:", answer)
        self.assertIn("Processed 2 documents.", answer)
        self.assertIn("Evidence-based findings", answer)
        self.assertIn(
            "Python is a programming language.", answer
        )
        self.assertIn(
            "Evidence source: https://a.example/python", answer
        )
        self.assertIn(
            "Section: Introduction (Overview > Introduction)",
            answer,
        )
        self.assertIn("Synthesized repeated findings:", answer)
        self.assertIn("Verification status summary:", answer)
        self.assertIn("INSUFFICIENT_EVIDENCE: 2", answer)
        self.assertIn("Research limitations:", answer)
        self.assertIn("Search coverage is not exhaustive.", answer)

    def test_research_without_query_shows_help(self):
        intent, answer = self.brain.process("research")

        self.assertEqual(intent, "research_help")
        self.assertIn("research <topic or question>", answer)

    def test_ordinary_question_does_not_start_deep_research(self):
        self.brain.research_engine = Mock()

        intent, answer = self.brain.process("What is Python?")

        self.brain.research_engine.research.assert_not_called()
        self.assertEqual(intent, "question")

    def test_creator_command_is_preserved(self):
        intent, answer = self.brain.process("Who created you?")
        self.brain.retrieval.retrieve.assert_not_called()
        self.assertEqual(intent, "creator")

    def test_learning_command_is_preserved(self):
        self.brain.learning.start.return_value = "Learning started"
        intent, answer = self.brain.process("learn CSS")
        self.brain.learning.start.assert_called_once_with("CSS")
        self.assertEqual(intent, "learning")

    def test_local_search_returns_indexed_passages_without_web_calls(self):
        self.brain.document_store.find_chunks.return_value = [{
            "id": 3,
            "title": "Photosynthesis overview",
            "section_title": "Definition",
            "heading_path": ("Photosynthesis", "Definition"),
            "text": "Photosynthesis converts light energy into chemical energy.",
            "source_url": "https://example.org/photosynthesis",
            "bm25_score": 2.75,
        }]
        self.brain.research_engine = None

        intent, answer = self.brain.process("search local photosynthesis")

        self.assertEqual(intent, "local_search_results")
        self.assertIn("Photosynthesis overview", answer)
        self.assertIn("BM25-derived", answer)
        self.brain.document_store.find_chunks.assert_called_once_with(
            "photosynthesis", limit=10
        )
        self.assertIsNone(self.brain.research_engine)

    def test_empty_local_search_does_not_trigger_web_discovery(self):
        self.brain.document_store.find_chunks.return_value = []
        self.brain.research_engine = None

        intent, answer = self.brain.process("search local rare topic")

        self.assertEqual(intent, "local_search_results")
        self.assertIn("No matching passages", answer)
        self.assertIsNone(self.brain.research_engine)

    def test_open_search_result_fetches_verifies_and_indexes_page(self):
        from types import SimpleNamespace
        from tools.search.extractor import ExtractionResult
        from tools.search.quality import SearchQuality

        result = SimpleNamespace(
            title="Photosynthesis",
            url="https://example.org/photosynthesis",
            snippet="Photosynthesis is how plants convert light energy into chemical energy.",
        )
        extraction = ExtractionResult(
            url=result.url,
            title="Photosynthesis",
            description="",
            text=(
                "Photosynthesis is the process by which green plants and other "
                "organisms convert light energy into chemical energy."
            ),
            content_type="text/html",
        )
        extractor = Mock()
        extractor.extract.return_value = extraction
        ingestion = SimpleNamespace(
            extractor=extractor,
            ingest_extraction=Mock(return_value=SimpleNamespace(document_id=42)),
        )
        self.brain.research_engine = SimpleNamespace(
            ingestion=ingestion,
            search_manager=SimpleNamespace(quality=SearchQuality()),
        )
        self.brain.last_search_query = "photosynthesis"
        self.brain.last_search_results = (result,)

        intent, answer = self.brain.process("open 1")

        self.assertEqual(intent, "opened_page")
        self.assertIn("Photosynthesis", answer)
        self.assertIn("document 42", answer)
        extractor.extract.assert_called_once_with(result.url, same_host=True)
        ingestion.ingest_extraction.assert_called_once_with(extraction)

    def test_open_search_result_rejects_irrelevant_fetched_page(self):
        from types import SimpleNamespace
        from tools.search.extractor import ExtractionResult
        from tools.search.quality import SearchQuality

        result = SimpleNamespace(
            title="Photosynthesis",
            url="https://example.org/photosynthesis",
            snippet="Photosynthesis is the process used by plants.",
        )
        extraction = ExtractionResult(
            url=result.url,
            title="Unrelated article",
            description="",
            text="This page only discusses the history of astronomy and stars.",
            content_type="text/html",
        )
        ingestion = SimpleNamespace(
            extractor=SimpleNamespace(extract=Mock(return_value=extraction)),
            ingest_extraction=Mock(),
        )
        self.brain.research_engine = SimpleNamespace(
            ingestion=ingestion,
            search_manager=SimpleNamespace(quality=SearchQuality()),
        )
        self.brain.last_search_query = "photosynthesis"
        self.brain.last_search_results = (result,)

        intent, answer = self.brain.process("open 1")

        self.assertEqual(intent, "open_rejected")
        self.assertIn("not added to the local index", answer)
        ingestion.ingest_extraction.assert_not_called()

    def test_open_requires_a_result_from_latest_search(self):
        intent, answer = self.brain.process("open 1")
        self.assertEqual(intent, "open_error")
        self.assertIn("latest search results", answer)


if __name__ == "__main__":
    unittest.main()
