from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any


def utc_text(value: datetime) -> str:
    value = value.astimezone(timezone.utc)
    return value.isoformat().replace("+00:00", "Z")


@dataclass(frozen=True, slots=True)
class Interaction:
    source: str
    target: str
    platform: str
    relation: str
    timestamp: datetime
    weight: float
    source_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        row = asdict(self)
        row["timestamp"] = utc_text(self.timestamp)
        return row


@dataclass(frozen=True, slots=True)
class DataSet:
    interactions: tuple[Interaction, ...]
    source_name: str
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Filters:
    platforms: tuple[str, ...] = ()
    relations: tuple[str, ...] = ()
    start_time: datetime | None = None
    end_time: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "platforms": list(self.platforms),
            "relations": list(self.relations),
            "start_time": utc_text(self.start_time) if self.start_time else None,
            "end_time": utc_text(self.end_time) if self.end_time else None,
        }


@dataclass(slots=True)
class GraphData:
    directed: Any
    undirected: Any
    interactions: tuple[Interaction, ...]
    filtered_count: int
    graph_warnings: list[str]


@dataclass(slots=True)
class AnalysisReport:
    input: dict[str, Any]
    analysis: dict[str, Any]
    results: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "1.0",
            "input": self.input,
            "analysis": self.analysis,
            "results": self.results,
        }

