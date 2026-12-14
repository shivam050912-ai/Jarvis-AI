import unittest

from intelligence.answer_modes import (
    MODE_RANGES,
    build_extractive_answer,
    parse_query_options,
    word_count,
)


class AnswerModeTests(unittest.TestCase):
    def setUp(self):
        self.text = (
            "Closures are functions that remember the variables from the scope in which they were created. "
            "This lets the function use those variables later, even after the outer function has finished running. "
            "In JavaScript, closures are commonly used for private state, callbacks, and function factories. "
            "The inner function keeps access to the lexical environment of its outer function, rather than receiving a fresh copy of those values. "
            "They are useful when a function needs to preserve context between calls."
        )

    def test_parses_single_and_combined_modes(self):
        parsed = parse_query_options("closures in JavaScript :deep")
        self.assertEqual(parsed.query, "closures in JavaScript")
        self.assertEqual(parsed.answer_mode, "deep")
        self.assertFalse(parsed.force_online)

        parsed = parse_query_options("closures in JavaScript :online :long")
        self.assertEqual(parsed.query, "closures in JavaScript")
        self.assertEqual(parsed.answer_mode, "long")
        self.assertTrue(parsed.force_online)

    def test_parses_online_mode_without_length_mode(self):
        parsed = parse_query_options("what is photosynthesis :online")
        self.assertEqual(parsed.query, "what is photosynthesis")
        self.assertTrue(parsed.force_online)
        self.assertEqual(parsed.answer_mode, "normal")

        compact = parse_query_options("closures:deep")
        self.assertEqual(compact.query, "closures")
        self.assertEqual(compact.answer_mode, "deep")

    def test_short_deep_and_long_word_ranges(self):
        for mode, bounds in MODE_RANGES.items():
            with self.subTest(mode=mode):
                result = build_extractive_answer(
                    [self.text], "closures in JavaScript", mode,
                    title="JavaScript closures",
                )
                self.assertGreaterEqual(result.word_count, min(bounds[0], 78))
                self.assertLessEqual(result.word_count, bounds[1])
                self.assertEqual(result.word_count, word_count(result.text.split("\n\nThe available", 1)[0]))
                if mode == "long":
                    self.assertFalse(result.complete)
                    self.assertIn("will not pad", result.text)
                else:
                    self.assertTrue(result.complete)

    def test_small_query_typo_can_match_relevant_source_sentence(self):
        result = build_extractive_answer(
            ["Photosynthesis is the process by which green plants make food using sunlight."],
            "what is photosynthesia", "normal", title="Photosynthesis",
        )
        self.assertIn("green plants", result.text)

    def test_long_mode_reaches_requested_range_when_source_supports_it(self):
        text = (
            "Photosynthesis is the process by which green plants make food using sunlight. "
            "Plants absorb light energy through chlorophyll in their leaves. "
            "They use that energy to turn water and carbon dioxide into glucose. "
            "Oxygen is released as part of this process and enters the atmosphere. "
            "The glucose provides chemical energy that plants use for growth and repair. "
            "During daylight, leaves take in carbon dioxide through tiny openings called stomata and absorb water transported from the roots. "
            "Plants store some glucose as starch, while other glucose molecules help build cellulose and other substances needed by cells. "
            "Animals and people depend on the oxygen and plant sugars that photosynthesis makes available throughout natural ecosystems."
        )
        result = build_extractive_answer(
            [text], "photosynthesis", "long", title="Photosynthesis",
        )
        self.assertTrue(result.complete)
        self.assertGreaterEqual(result.word_count, 110)
        self.assertLessEqual(result.word_count, 120)

    def test_does_not_invent_words_when_source_is_too_short(self):
        result = build_extractive_answer(
            ["A closure remembers its lexical scope."],
            "closure", "long", title="JavaScript closures",
        )
        self.assertFalse(result.complete)
        self.assertIn("will not pad", result.text)

    def test_matching_title_alone_cannot_make_unrelated_sentence_evidence(self):
        result = build_extractive_answer(
            ["A variable is a named storage location."],
            "Python", title="Python",
        )
        self.assertEqual(result.text, "")
        self.assertFalse(result.complete)

    def test_definition_is_preferred_over_incidental_mid_article_mention(self):
        result = build_extractive_answer(
            [
                "Embedded within the stroma are stacks of thylakoids, which are the site of photosynthesis. "
                "Photosynthesis is the process by which green plants convert light energy into chemical energy. "
                "Plants use this energy to make sugars from carbon dioxide and water."
            ],
            "photosynthesis", "normal", title="Photosynthesis",
        )
        self.assertIn("Photosynthesis is the process", result.text)
        self.assertNotIn("Embedded within the stroma", result.text)

    def test_deep_answer_starts_with_definition_not_incidental_topic_mention(self):
        result = build_extractive_answer(
            [
                "Embedded within the stroma are stacks of thylakoids (grana), which are the site of photosynthesis. "
                "Photosynthesis is the process by which green plants convert light energy into chemical energy. "
                "Plants use this energy to make sugars from carbon dioxide and water."
            ],
            "photosynthesis", "deep", title="Photosynthesis",
        )
        self.assertTrue(result.text.startswith("Photosynthesis is the process"))
        self.assertNotIn("Embedded within the stroma", result.text)

    def test_deep_answer_does_not_cross_origin_section_heading(self):
        result = build_extractive_answer(
            [
                "Photosynthesis is the process by which plants convert light energy into chemical energy. "
                "Plants use this energy to produce sugars from water and carbon dioxide. "
                "Origin Photosynthesis is not an accident. "
                "It happens because its building blocks occur in space and get included when planets form."
            ],
            "photosynthesis", "deep", title="Photosynthesis",
        )
        self.assertIn("Photosynthesis is the process", result.text)
        self.assertNotIn("building blocks occur in space", result.text)

    def test_title_support_is_scoped_to_its_own_source(self):
        result = build_extractive_answer(
            [
                "Python variables are named storage locations.",
                "Platform access lets applications interact with the operating system.",
            ],
            "Python",
            source_titles=("Python", "platform"),
        )

        self.assertIn("Python variables are named storage locations", result.text)
        self.assertNotIn("Platform access", result.text)


    def test_rejects_javascript_closures_for_tallest_building_question(self):
        result = build_extractive_answer(
            ["Unlike many other languages, JavaScript does not have a mechanism which allows you to create encapsulated instance variables within an object."],
            "which is the highest building of world",
            title="Closures in JavaScript Explained with Examples",
        )
        self.assertFalse(result.text)


    def test_rejects_rowhammer_js_page_for_js_definition(self):
        result = build_extractive_answer(
            ["Rowhammer.js is an ingenious browser-based demonstration. It explores a technique involving computer memory."],
            "JavaScript",
            title="JavaScript - Wikipedia",
        )
        self.assertFalse(result.text)

    def test_accepts_javascript_language_description(self):
        result = build_extractive_answer(
            ["JavaScript is a programming language commonly used to create interactive web pages."],
            "JavaScript",
            title="JavaScript - Wikipedia",
        )
        self.assertIn("programming language", result.text)

    def test_rejects_sexual_reproduction_for_asexual_reproduction(self):
        result = build_extractive_answer(
            ["Sexual reproduction occurs when sperm fertilizes an egg. Asexual reproduction involves one parent."],
            "asexual reproduction", "normal", title="Sexual reproduction",
        )
        self.assertFalse(result.text)

    def test_rejects_india_country_intro_for_capital_question(self):
        result = build_extractive_answer(
            ["India is a country in southern Asia. With over 1.3 billion people, India is the most populous democracy in the world."],
            "capital of India",
            title="List of state and union territory capitals in India",
        )
        self.assertFalse(result.text)

    def test_accepts_direct_national_capital_sentence(self):
        result = build_extractive_answer(
            ["New Delhi is the capital of India."],
            "capital of India",
            title="India",
        )
        self.assertIn("New Delhi", result.text)

    def test_removes_duplicate_sentences(self):
        result = build_extractive_answer(
            [
                "Photosynthesis lets green plants make food using sunlight. "
                "Green plants make food using sunlight through photosynthesis."
            ],
            "photosynthesis", "normal", title="Photosynthesis",
        )
        self.assertEqual(result.text.count("sunlight"), 1)


if __name__ == "__main__":
    unittest.main()
