"""Typed graph state and structured decisions."""
from typing import Any, Literal, TypedDict
from pydantic import BaseModel, ConfigDict, Field
from chat_service.schemas.chat import AnswerStatus, SourceNode


class QueryPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: Literal["all", "visual", "excel", "mixed", "greeting"]
    query: str = Field(max_length=4000)
    visual_query: str = Field(max_length=4000)
    excel_query: str = Field(max_length=4000)


class AnswerDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["answered", "partial", "insufficient"]
    answer: str = Field(max_length=16000)


class RAGState(TypedDict, total=False):
    message: str
    history: list[dict[str, str]]
    plan: QueryPlan
    hits: list[dict[str, Any]]
    missing: list[str]
    answer: str
    status: AnswerStatus
    source_nodes: list[SourceNode]
