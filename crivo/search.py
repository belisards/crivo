"""Search transport result, independent of persistence and any one provider."""

from dataclasses import dataclass, field


@dataclass
class SearchResult:
    records: list[dict]
    provenance: dict = field(default_factory=dict)
    raw_pages: list[dict] = field(default_factory=list)
