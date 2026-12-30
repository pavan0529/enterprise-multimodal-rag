import logging
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pymongo.errors import ConnectionFailure, PyMongoError

from chat_service.api.v1.health import router as health_router
from chat_service.api.v1.chat import router as chat_router
from chat_service.services.chat_service import ChatService, ChatBusyError
from chat_service.services.model_service import ProviderError
from shared.core.config import Settings

log = logging.getLogger(__name__)


def create_app(settings=None, chat_service=None):
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = settings or Settings.load()
    app = FastAPI(title="Enterprise Knowledge Chat Service", version="0.1.0",
                  description="Document-grounded answers, persistent conversation history and visual/data citations.")
    app.state.settings = settings
    app.state.chat_service = chat_service or ChatService(settings)
    app.include_router(health_router)
    app.include_router(chat_router)
    directory = settings.data_dir / "screenshots"
    directory.mkdir(parents=True, exist_ok=True)
    app.mount("/screenshots", StaticFiles(directory=directory, follow_symlink=False), name="screenshots")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.exception_handler(ChatBusyError)
    async def busy(_request: Request, exc: ChatBusyError):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(ProviderError)
    async def provider_error(_request: Request, _exc: ProviderError):
        return JSONResponse(status_code=502, content={"detail": "Claude request failed. Check key, credits and provider access."})

    @app.exception_handler(PyMongoError)
    async def database_error(_request: Request, exc: PyMongoError):
        log.error("Chat database operation failed (%s)", type(exc).__name__)
        return JSONResponse(status_code=503 if isinstance(exc, ConnectionFailure) else 500,
                            content={"detail": "MongoDB operation failed. Check Atlas access and index readiness."})

    @app.exception_handler(ValueError)
    async def configuration_error(_request: Request, _exc: ValueError):
        return JSONResponse(status_code=400, content={"detail": "Check local configuration and input."})

    @app.middleware("http")
    async def protect_local_chat(request: Request, call_next):
        if request.method == "POST":
            origin = request.headers.get("origin")
            if origin is not None and origin not in {
                "http://localhost:8000", "http://127.0.0.1:8000", "http://testserver"
            }:
                return JSONResponse(status_code=403, content={"detail": "Origin not permitted"})
        try:
            return await call_next(request)
        except Exception as exc:
            log.error("Chat operation failed (%s)", type(exc).__name__)
            return JSONResponse(status_code=500, content={"detail": "Chat operation failed. Check local settings."})

    return app
