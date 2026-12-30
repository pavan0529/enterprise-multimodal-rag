from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from chat_service.schemas.health import HealthResponse
from chat_service.services.health_service import health_status

router = APIRouter()


@router.get("/health", response_model=HealthResponse, responses={503: {"model": HealthResponse}})
def health(request: Request):
    code, result = health_status(request.app.state.settings)
    return JSONResponse(content=result, status_code=code)
