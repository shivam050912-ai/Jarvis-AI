import unittest

from intelligence.search_benchmark import (
    SearchBenchmark, SearchBenchmarkCase,
)


class SearchBenchmarkTests(unittest.TestCase):
    def test_calculates_precision_mrr_and_ndcg(self):
        cases = [SearchBenchmarkCase("python", ("good",))]
        report = SearchBenchmark().evaluate(
            cases, lambda _query: [{"canonical_url": "bad"}, {"canonical_url": "good"}], k=2
        )
        self.assertEqual(report.evaluated_count, 1)
        self.assertEqual(report.mean_precision_at_k, 0.5)
        self.assertEqual(report.mean_reciprocal_rank, 0.5)
        self.assertGreater(report.mean_ndcg_at_k, 0.0)

    def test_exact_top_result_has_full_reciprocal_rank(self):
        report = SearchBenchmark().evaluate(
            [SearchBenchmarkCase("python", ("good",))],
            lambda _query: [{"url": "good"}, {"url": "other"}],
            k=5,
        )
        self.assertEqual(report.mean_reciprocal_rank, 1.0)
        self.assertEqual(report.mean_precision_at_k, 0.2)
        self.assertEqual(report.mean_ndcg_at_k, 1.0)

    def test_invalid_benchmark_case_is_rejected(self):
        with self.assertRaises(ValueError):
            SearchBenchmarkCase("", ("id",))

    def test_invalid_k_is_rejected(self):
        with self.assertRaises(ValueError):
            SearchBenchmark().evaluate(
                [SearchBenchmarkCase("python", ("good",))], lambda _q: [], k=0
            )


if __name__ == "__main__":
    unittest.main()
