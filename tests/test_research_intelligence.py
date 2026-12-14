import unittest

from intelligence.research_intelligence import ResearchQueryIntelligence


class ResearchQueryIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = ResearchQueryIntelligence()

    def test_valid_short_topics_are_searched_without_topic_specific_prompts(self):
        for query in ("what is python", "what is radical", "raw"):
            with self.subTest(query=query):
                profile = self.engine.analyze(query)
                self.assertFalse(profile.requires_clarification)
                self.assertTrue(profile.search_queries)

    def test_disambiguated_topics_are_researched(self):
        for query in ("python snake", "python programming language", "radical mathematics"):
            with self.subTest(query=query):
                profile = self.engine.analyze(query)
                self.assertFalse(profile.requires_clarification)
                self.assertTrue(profile.search_queries)

    def test_greeting_with_addressee_is_not_a_search(self):
        profile = self.engine.analyze("hello fransis")
        self.assertTrue(profile.is_greeting)
        self.assertEqual(profile.search_queries, ())

    def test_person_question_expands_to_biography_queries(self):
        profile = self.engine.analyze("who was Albert Einstein")
        self.assertEqual(profile.topic, "Albert Einstein")
        self.assertIn("Albert Einstein biography", profile.search_queries)
        self.assertIn("who was Albert Einstein", profile.search_queries)

    def test_capital_query_fans_out_to_focused_variants(self):
        profile = self.engine.analyze("capital of India")
        self.assertEqual(profile.search_queries, (
            "capital of India",
            "capital of India overview",
            "capital of India guide",
        ))

    def test_tallest_building_query_is_normalized_and_expanded(self):
        profile = self.engine.analyze("which is the highest building of world")
        self.assertEqual(profile.topic, "highest building of world")
        self.assertEqual(len(profile.search_queries), 4)
        self.assertTrue(all("building" in item.casefold() for item in profile.search_queries))

    def test_definition_question_uses_generic_definition_expansion(self):
        profile = self.engine.analyze("what is exponent")
        self.assertIn("exponent definition", profile.search_queries)
        self.assertIn("exponent explained", profile.search_queries)

    def test_unrelated_evidence_is_rejected(self):
        self.assertFalse(self.engine.evidence_matches(
            "highest building of world",
            "Unlike many other languages, JavaScript does not allow building closures in objects.",
            "Closures in JavaScript Explained",
        ))

    def test_asexual_and_sexual_are_not_fuzzy_equivalents(self):
        self.assertTrue(ResearchQueryIntelligence.title_scope_mismatch(
            "asexual reproduction", "Sexual reproduction"
        ))
        self.assertFalse(ResearchQueryIntelligence.terms_match("asexual", "sexual"))
        self.assertFalse(ResearchQueryIntelligence.evidence_matches(
            "asexual reproduction",
            "Sexual reproduction occurs when sperm fertilizes an egg.",
            "Sexual reproduction",
        ))

    def test_nonsense_single_token_is_not_sent_to_search(self):
        profile = self.engine.analyze("jsjjs")
        self.assertTrue(profile.is_gibberish)
        self.assertEqual(profile.search_queries, ())


    def test_google_style_search_operators_are_preserved(self):
        query = 'site:gov.in climate change after:2024-01-01'
        profile = self.engine.analyze(query)
        self.assertEqual(profile.search_queries, (query,))
        self.assertEqual(self.engine.normalize_terms(query), ("climate", "change"))

    def test_relevant_snake_evidence_is_accepted(self):
        self.assertTrue(self.engine.evidence_matches(
            "what is python snake",
            "The reticulated python is a snake species native to South and Southeast Asia.",
            "Reticulated python",
        ))


if __name__ == "__main__":
    unittest.main()
