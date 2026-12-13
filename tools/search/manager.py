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
    def __init__(self, quality=None, max_workers=4):
        if not isinstance(max_workers, int) or max_workers < 1:
            raise ValueError("max_workers must be a positive integer")

        self.connectors = []
        self.quality = quality or SearchQuality()
        self.max_workers = max_workers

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

                if previous is None or score > previous[1]:
                    candidates[key] = (result, score, current_order)

        ranked = sorted(
            candidates.values(),
            key=lambda item: (-item[1], item[2])
        )
        report.results = [item[0] for item in ranked]

        return report
