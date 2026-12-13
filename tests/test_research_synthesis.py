import unittest
from types import SimpleNamespace

from intelligence.research_synthesis import ResearchSynthesizer


class ResearchSynthesisTests(unittest.TestCase):
    def make_candidate(
        self, text, kind="key_statement", term="",
        definition="", url="", canonical_url="",
        section="", heading_path=(),
    ):
        return SimpleNamespace(
            text=text,
            kind=kind,
            term=term,
            definition=definition,
            source_url=url,
            canonical_url=canonical_url or url,
            section_title=section,
            heading_path=heading_path,
        )

    def make_report(self):
        repeated = SimpleNamespace(
            text="Python stores values.",
            source_page_count=2,
            source_independence="unknown",
        )
        conflict = SimpleNamespace(
            first_claim="Python is interpreted.",
            second_claim="Python is not interpreted.",
            rationale="Explicit negation differs.",
            source_independence="unknown",
        )
        analysis = SimpleNamespace(
            candidate_count=3,
            claims=(repeated,),
            repeated_claims=(repeated,),
            contradictions=(conflict,),
        )

        definition = "Python is a programming language."
        candidate_a = self.make_candidate(
            definition,
            kind="definition",
            term="Python",
            definition=definition,
            url="https://a.example/python",
            section="Introduction",
            heading_path=("Overview", "Introduction"),
        )
        candidate_b = self.make_candidate(
            definition,
            kind="definition",
            term="Python",
            definition=definition,
            url="https://b.example/python",
            section="Getting started",
            heading_path=("Guide", "Getting started"),
        )
        candidate_c = self.make_candidate(
            "Python supports multiple programming paradigms.",
            url="https://b.example/python",
            section="Features",
            heading_path=("Guide", "Features"),
        )

        sources = (
            SimpleNamespace(
                ingestion_result=SimpleNamespace(
                    processing=SimpleNamespace(
                        candidates=(candidate_a,)
                    )
                ),
                error="",
            ),
            SimpleNamespace(
                ingestion_result=SimpleNamespace(
                    processing=SimpleNamespace(
                        candidates=(candidate_b, candidate_c)
                    )
                ),
                error="",
            ),
            SimpleNamespace(ingestion_result=None, error="timeout"),
        )
        verifications = (
            SimpleNamespace(status="INSUFFICIENT_EVIDENCE", error=""),
            SimpleNamespace(status="SUPPORTED", error=""),
            SimpleNamespace(status="", error="storage failed"),
        )
        return SimpleNamespace(
            analysis=analysis,
            sources=sources,
            verification_results=verifications,
        )

    def test_synthesizes_research_overview(self):
        result = ResearchSynthesizer().synthesize(
            self.make_report()
        )

        self.assertIn("2 document(s)", result.overview)
        self.assertIn("3 attempted page(s)", result.overview)
        self.assertIn("3 evidence candidate(s)", result.overview)
        self.assertIn("1 repeated finding(s)", result.overview)

    def test_preserves_repeated_finding_provenance(self):
        result = ResearchSynthesizer().synthesize(
            self.make_report()
        )

        self.assertEqual(
            result.findings,
            (("Python stores values.", 2, "unknown"),),
        )

    def test_conflicts_are_labelled_as_potential(self):
        result = ResearchSynthesizer().synthesize(
            self.make_report()
        )

        self.assertEqual(len(result.conflicts), 1)
        self.assertEqual(
            result.conflicts[0][3],
            "unknown",
        )

    def test_verification_outcomes_are_counted(self):
        result = ResearchSynthesizer().synthesize(
            self.make_report()
        )

        self.assertEqual(
            dict(result.verification_counts),
            {
                "INSUFFICIENT_EVIDENCE": 1,
                "SUPPORTED": 1,
            },
        )

    def test_limitations_are_disclosed(self):
        result = ResearchSynthesizer().synthesize(
            self.make_report()
        )

        self.assertTrue(
            any("independence is unknown" in item
                for item in result.limitations)
        )
        self.assertTrue(
            any("not assigned independent source groups" in item
                for item in result.limitations)
        )
        self.assertTrue(
            any("failed for 1 claim" in item
                for item in result.limitations)
        )
        self.assertTrue(
            any("could not be processed" in item
                for item in result.limitations)
        )

    def test_evidence_findings_preserve_text_and_provenance(self):
        result = ResearchSynthesizer().synthesize(
            self.make_report()
        )

        self.assertEqual(len(result.evidence_findings), 2)
        finding = result.evidence_findings[0]

        self.assertEqual(finding.kind, "definition")
        self.assertEqual(finding.term, "Python")
        self.assertEqual(
            finding.text,
            "Python is a programming language.",
        )
        self.assertEqual(finding.source_page_count, 2)
        self.assertEqual(
            finding.source_urls,
            (
                "https://a.example/python",
                "https://b.example/python",
            ),
        )
        self.assertEqual(len(finding.sections), 2)

    def test_same_canonical_page_counts_once(self):
        first = self.make_candidate(
            "Python is dynamically typed.",
            url="https://a.example/python",
            canonical_url="https://a.example/python",
        )
        second = self.make_candidate(
            "Python is dynamically typed.",
            url="https://a.example/python?ref=guide",
            canonical_url="https://a.example/python",
        )
        source = SimpleNamespace(
            ingestion_result=SimpleNamespace(
                processing=SimpleNamespace(
                    candidates=(first, second)
                )
            ),
            error="",
        )
        report = SimpleNamespace(
            analysis=SimpleNamespace(
                candidate_count=2,
                claims=(),
                repeated_claims=(),
                contradictions=(),
            ),
            sources=(source,),
            verification_results=(),
        )

        result = ResearchSynthesizer().synthesize(report)
        finding = result.evidence_findings[0]

        self.assertEqual(finding.source_page_count, 1)
        self.assertEqual(len(finding.source_urls), 2)

    def test_evidence_findings_respect_display_limit(self):
        candidates = tuple(
            self.make_candidate(
                f"Distinct research statement number {index}.",
                url="https://a.example/research",
            )
            for index in range(10)
        )
        source = SimpleNamespace(
            ingestion_result=SimpleNamespace(
                processing=SimpleNamespace(
                    candidates=candidates
                )
            ),
            error="",
        )
        report = SimpleNamespace(
            analysis=SimpleNamespace(
                candidate_count=10,
                claims=(),
                repeated_claims=(),
                contradictions=(),
            ),
            sources=(source,),
            verification_results=(),
        )

        result = ResearchSynthesizer().synthesize(report)

        self.assertEqual(len(result.evidence_findings), 8)
        self.assertEqual(result.omitted_evidence_count, 2)
        self.assertTrue(
            any("2 additional distinct evidence finding(s)"
                in item for item in result.limitations)
        )


if __name__ == "__main__":
    unittest.main()
