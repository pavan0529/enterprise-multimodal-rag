"""Public chat request, answer and citation contracts."""
from datetime import datetime
from typing import Annotated, Any, Literal
from pydantic import BaseModel, Field, StringConstraints

UserId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                           max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")]
Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class ChatRequest(BaseModel):
    user_id: UserId
    message: Message


class SourceNode(BaseModel):
    citation_id: int
    file_name: str
    file_type: str
    source_type: Literal["visual", "excel"]
    score: float | None = None
    text: str
    page_number: int | None = None
    slide_number: int | None = None
    screenshot_url: str | None = None
    screenshot_available: bool | None = None
    sheet_name: str | None = None
    row_start: int | None = None
    row_end: int | None = None
    row_data: list[dict[str, Any]] | None = None
    header_context: dict[str, Any] | None = None


AnswerStatus = Literal["answered", "partial", "insufficient", "greeting"]


class ChatResponse(BaseModel):
    user_id: str
    message_id: str
    answer: str
    status: AnswerStatus
    source_nodes: list[SourceNode] = Field(default_factory=list)


class ConversationTurn(ChatResponse):
    message: str
    created_at: datetime


class HistoryResponse(BaseModel):
    user_id: str
    turns: list[ConversationTurn]
