from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator
from pydantic.json_schema import SkipJsonSchema


class FileSelection(BaseModel):
    files: list[str] = Field(default_factory=list, max_length=1000,
                             description="Relative document filenames; empty means all inputs.")


class PlanItem(BaseModel):
    file: str
    pipeline: Literal["visual", "excel"]
    size_bytes: int


class StatusItem(BaseModel):
    file_name: str
    status: Literal["already_indexed", "needs_ingestion_or_asset_restore"]


class IngestResult(BaseModel):
    file_name: str
    status: Literal["complete", "skipped", "failed"]
    units: int = 0
    vectors: int = 0
    detail: str = ""


class IndexResult(BaseModel):
    name: str
    created: bool
    queryable: bool


class RetrieveRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    top_k: SkipJsonSchema[int] = Field(default=5, ge=1, le=20)

    @field_validator("question")
    @classmethod
    def nonblank_question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Question must not be blank")
        return value


class RetrievalHit(BaseModel):
    score: float | None
    text: str
    metadata: dict[str, Any]


class HealthResponse(BaseModel):
    status: Literal["healthy", "unavailable"]
    atlas_connected: bool
    anthropic_key_configured: bool
    llama_key_configured: bool
    windows: bool
    note: str
