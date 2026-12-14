"""Small, dependency-free retrieval benchmark metrics for JARVIS.

The benchmark accepts a retrieval callback and judged relevant document IDs
(or canonical URLs), allowing offline and live retrieval runs to be compared
without confusing unit-test pass rates with factual answer accuracy.
"""
from dataclasses import dataclass, field
from math import log2


@dataclass(frozen=True)
class SearchBenchmarkCase:
    query: str
    relevant_ids: tuple

    def __post_init__(self):
        if not isinstance(self.query, str) or not self.query.strip():
            raise ValueError("Benchmark query must be a non-empty string")
        if not isinstance(self.relevant_ids, (tuple, list, set)):
            raise TypeError("relevant_ids must be an iterable of identifiers")
        if not self.relevant_ids or any(
            not isinstance(item, str) or not item.strip()
            for item in self.relevant_ids
        ):
            raise ValueError("Each benchmark case needs relevant string identifiers")


@dataclass(frozen=True)
class SearchBenchmarkResult:
    query: str
    precision_at_k: float
    reciprocal_rank: float
    ndcg_at_k: float
    relevant_found: int
    result_count: int


@dataclass(frozen=True)
class SearchBenchmarkReport:
    k: int
    evaluated_count: int
    mean_precision_at_k: float
    mean_reciprocal_rank: float
    mean_ndcg_at_k: float
    results: tuple = field(default_factory=tuple)


class SearchBenchmark:
    @staticmethod
    def _identity(item):
        if isinstance(item, str):
            return item
        if isinstance(item, dict):
            for key in ("canonical_url", "url", "source_url", "id"):
                value = item.get(key)
                if value is not None and str(value).strip():
                    return str(value)
        for key in ("canonical_url", "url", "source_url", "id"):
            value = getattr(item, key, None)
            if value is not None and str(value).strip():
                return str(value)
        return ""

    def evaluate(self, cases, retrieve, k=5):
        if not callable(retrieve):
            raise TypeError("retrieve must be callable")
        if not isinstance(k, int) or isinstance(k, bool) or k < 1:
            raise ValueError("k must be a positive integer")
        cases = tuple(cases)
        if not cases:
            raise ValueError("At least one benchmark case is required")

        results = []
        for case in cases:
            if not isinstance(case, SearchBenchmarkCase):
                raise TypeError("cases must contain SearchBenchmarkCase values")
            found = retrieve(case.query)
            if found is None:
                found = ()
            ranked = [self._identity(item) for item in found]
            ranked = [item for item in ranked if item]
            relevant = set(case.relevant_ids)
            hits = [1 if item in relevant else 0 for item in ranked[:k]]
            precision = sum(hits) / k
            reciprocal_rank = 0.0
            for index, hit in enumerate(hits, start=1):
                if hit:
                    reciprocal_rank = 1.0 / index
                    break
            dcg = sum(
                hit / log2(index + 1)
                for index, hit in enumerate(hits, start=1)
            )
            ideal_hits = min(len(relevant), k)
            idcg = sum(
                1.0 / log2(index + 1)
                for index in range(1, ideal_hits + 1)
            )
            ndcg = dcg / idcg if idcg else 0.0
            results.append(SearchBenchmarkResult(
                query=case.query,
                precision_at_k=precision,
                reciprocal_rank=reciprocal_rank,
                ndcg_at_k=ndcg,
                relevant_found=sum(hits),
                result_count=len(ranked),
            ))

        count = len(results)
        return SearchBenchmarkReport(
            k=k,
            evaluated_count=count,
            mean_precision_at_k=sum(x.precision_at_k for x in results) / count,
            mean_reciprocal_rank=sum(x.reciprocal_rank for x in results) / count,
            mean_ndcg_at_k=sum(x.ndcg_at_k for x in results) / count,
            results=tuple(results),
        )
