from typing import Annotated
from fastapi import APIRouter, Request, Query
from chat_service.schemas.chat import ChatRequest, ChatResponse, HistoryResponse, UserId

router = APIRouter()


@router.post("/chat", response_model=ChatResponse)
def chat(request: Request, body: ChatRequest):
    return request.app.state.chat_service.chat(body.user_id, body.message)


@router.get("/history/{user_id}", response_model=HistoryResponse)
def history(request: Request, user_id: UserId,
            limit: Annotated[int, Query(ge=1, le=50)] = 10):
    return request.app.state.chat_service.history(user_id, limit)
