from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str = ""
    source: str = ""

    def __post_init__(self):
        if not self.title.strip():
            raise ValueError("Search result title cannot be empty")
        if not self.url.strip():
            raise ValueError("Search result URL cannot be empty")


class SearchConnector(ABC):
    name = "unnamed"

    def is_available(self):
        return True

    @abstractmethod
    def search(self, query):
        raise NotImplementedError
