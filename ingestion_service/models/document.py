from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class SourceFile:
    path: Path
    logical_name: str
    file_id: str
    checksum: str
    file_type: str


@dataclass(frozen=True)
class KnowledgeUnit:
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class IngestionResult:
    file_name: str
    status: str
    units: int = 0
    vectors: int = 0
    detail: str = ""
