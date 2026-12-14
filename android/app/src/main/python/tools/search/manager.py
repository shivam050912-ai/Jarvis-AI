from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace

from tools.search.base import SearchConnector, SearchResult
from tools.search.quality import SearchQuality


@dataclass
class SearchReport:
    results: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    rejected: list = field(default_factory=list)


class SearchManager:
    DEFAULT_PROVIDER_PRIORITY = (
        "google", "bing", "duckduckgo_lite", "wikipedia"
    )

    def __init__(self, quality=None, max_workers=4, provider_priority=None, provider_weights=None):
        if not isinstance(max_workers, int) or isinstance(max_workers, bool) or max_workers < 1:
            raise ValueError("max_workers must be a positive integer")

        self.connectors = []
        self.quality = quality or SearchQuality()
        self.max_workers = max_workers
        priority = self.DEFAULT_PROVIDER_PRIORITY if provider_priority is None else provider_priority
        if not isinstance(priority, (tuple, list)) or any(
            not isinstance(item, str) or not item.strip() for item in priority
        ):
            raise ValueError("provider_priority must be a sequence of non-empty names")
        if len(set(priority)) != len(priority):
            raise ValueError("provider_priority cannot contain duplicates")
        self.provider_priority = tuple(priority)
        self.provider_weights = dict(provider_weights or {"google": 3})
        if any(
            not isinstance(name, str) or not isinstance(weight, int)
            or isinstance(weight, bool) or weight < 1
            for name, weight in self.provider_weights.items()
        ):
            raise ValueError("provider weights must be positive integers")

    def _provider_rank(self, name):
        try:
            return self.provider_priority.index(name)
        except ValueError:
            return len(self.provider_priority)

    def register(self, connector):
        if not isinstance(connector, SearchConnector):
            raise TypeError("Connector must implement SearchConnector")

        if any(c.name == connector.name for c in self.connectors):
            raise ValueError(f"Duplicate connector: {connector.name}")

        self.connectors.append(connector)

    def _fetch(self, connector, query):
        try:
            if not connector.is_available():
                return connector, [], None

            results = connector.search(query)
            return connector, results, None
        except Exception as error:
            return connector, [], str(error)

    def search(self, query):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Search query cannot be empty")

        query = query.strip()
        report = SearchReport()
        candidates = {}

        if not self.connectors:
            return report

        workers = min(self.max_workers, len(self.connectors))

        with ThreadPoolExecutor(max_workers=workers) as executor:
            fetched = list(executor.map(
                lambda c: self._fetch(c, query),
                self.connectors
            ))

        order = 0

        for connector, results, error in fetched:
            if error is not None:
                report.errors.append({
                    "source": connector.name,
                    "error": error,
                })
                continue

            if results is None:
                report.errors.append({
                    "source": connector.name,
                    "error": "Connector returned None",
                })
                continue

            try:
                iterator = iter(results)
            except Exception as error:
                report.errors.append({
                    "source": connector.name,
                    "error": str(error),
                })
                continue

            while True:
                try:
                    result = next(iterator)
                except StopIteration:
                    break
                except Exception as error:
                    report.errors.append({
                        "source": connector.name,
                        "error": str(error),
                    })
                    break

                current_order = order
                order += 1

                if not isinstance(result, SearchResult):
                    report.errors.append({
                        "source": connector.name,
                        "error": "Connector must return SearchResult objects",
                    })
                    continue

                if not result.source:
                    result = replace(result, source=connector.name)

                try:
                    evaluation = self.quality.evaluate(query, result)
                except Exception as error:
                    report.errors.append({
                        "source": connector.name,
                        "error": str(error),
                    })
                    continue

                if not evaluation["relevant"]:
                    report.rejected.append({
                        "source": result.source,
                        "title": result.title,
                        "reason": (
                            "invalid_url" if not evaluation["valid_url"]
                            else "below_relevance_threshold"
                        ),
                        "quality": evaluation,
                    })
                    continue

                key = evaluation["normalized_url"]
                score = evaluation["relevance"]
                previous = candidates.get(key)
                # Relevance decides duplicate retention first. Provider
                # preference is only a tie-breaker, never a reason to keep a
                # noticeably weaker copy of the same page.
                current_key = (
                    -score, self._provider_rank(result.source), current_order
                )
                previous_key = (
                    -previous[1],
                    self._provider_rank(previous[0].source),
                    previous[2],
                ) if previous is not None else None
                if previous is None or current_key < previous_key:
                    candidates[key] = (result, score, current_order)

        # Rank across providers by relevance bands first. Within a narrow
        # band, weighted provider interleaving preserves source diversity and
        # the configured primary-provider preference. A substantially more
        # relevant Bing/DDG result can therefore outrank a weaker Google hit.
        bands = {}
        for item in candidates.values():
            band = min(20, int(item[1] / 0.05))
            bands.setdefault(band, {}).setdefault(item[0].source, []).append(item)

        provider_order = list(self.provider_priority)
        provider_order.extend(
            name
            for source_buckets in bands.values()
            for name in source_buckets
            if name not in provider_order
        )
        ranked = []
        for band in sorted(bands, reverse=True):
            buckets = bands[band]
            for items in buckets.values():
                items.sort(key=lambda item: (-item[1], item[2]))
            while any(buckets.get(name) for name in provider_order):
                progressed = False
                for name in provider_order:
                    bucket = buckets.get(name, [])
                    weight = self.provider_weights.get(name, 1)
                    for _ in range(weight):
                        if bucket:
                            ranked.append(bucket.pop(0))
                            progressed = True
                if not progressed:
                    break

        report.results = [item[0] for item in ranked]
        return report
