from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str = ""
    source: str = ""
    relevance_score: float = 0.0
    source_type: str = ""
    source_signals: tuple = ()
    metadata_completeness: float = 0.0

    def __post_init__(self):
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("Search result title must be a non-empty string")
        if not isinstance(self.url, str) or not self.url.strip():
            raise ValueError("Search result URL must be a non-empty string")
        if not isinstance(self.snippet, str) or not isinstance(self.source, str):
            raise TypeError("Search result snippet and source must be strings")
        if (not isinstance(self.relevance_score, (int, float))
                or isinstance(self.relevance_score, bool)
                or not 0.0 <= self.relevance_score <= 1.0):
            raise ValueError("Search result relevance_score must be between 0 and 1")
        if not isinstance(self.source_type, str):
            raise TypeError("Search result source_type must be a string")
        if not isinstance(self.source_signals, tuple) or any(
            not isinstance(item, str) for item in self.source_signals
        ):
            raise TypeError("Search result source_signals must be a tuple of strings")
        if (not isinstance(self.metadata_completeness, (int, float))
                or isinstance(self.metadata_completeness, bool)
                or not 0.0 <= self.metadata_completeness <= 1.0):
            raise ValueError("metadata_completeness must be between 0 and 1")


class SearchConnector(ABC):
    name = "unnamed"

    def is_available(self):
        return True

    @abstractmethod
    def search(self, query):
        raise NotImplementedError
