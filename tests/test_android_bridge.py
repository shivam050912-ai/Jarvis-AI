import unittest
from types import SimpleNamespace
from unittest.mock import patch

import android_bridge
from android_bridge import speech_text, get_last_report_text


class AndroidBridgeTests(unittest.TestCase):
    def test_speech_text_omits_source_titles_urls_and_citations(self):
        answer = (
            "Photosynthesis is the process by which plants make food.\n\n"
            "Sources: [Plant Biology](https://example.com/plant) [1]"
        )
        spoken = speech_text(answer)
        self.assertIn("Photosynthesis is the process", spoken)
        self.assertNotIn("https://", spoken)
        self.assertNotIn("Plant Biology", spoken)
        self.assertNotIn("Sources", spoken)

    def test_last_report_export_returns_latest_brain_report(self):
        with patch.object(android_bridge, "_brain", SimpleNamespace(
            last_research_report_text="Research report text"
        )):
            self.assertEqual(get_last_report_text(), "Research report text")

    def test_last_report_export_is_empty_before_research(self):
        with patch.object(android_bridge, "_brain", None):
            self.assertEqual(get_last_report_text(), "")


if __name__ == "__main__":
    unittest.main()
