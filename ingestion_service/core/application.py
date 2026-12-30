import logging
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pymongo.errors import ConnectionFailure, PyMongoError

from shared.core.config import Settings
from ingestion_service.api.v1.ingestion import router
from ingestion_service.services.api_service import (
    IngestionOperations, IngestionBusyError, DocumentSelectionError
)
from ingestion_service.utils.log import configure_logging

log = logging.getLogger(__name__)


def create_app(settings=None):
    configure_logging()
    app = FastAPI(title="Enterprise Document Ingestion", version="0.1.0",
                  description="Document planning, ingestion, indexing and vector retrieval.")
    app.state.operations = IngestionOperations(settings or Settings.load())
    app.include_router(router)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.exception_handler(IngestionBusyError)
    async def busy(_request: Request, exc: IngestionBusyError):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(DocumentSelectionError)
    async def selection(_request: Request, exc: DocumentSelectionError):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(FileNotFoundError)
    async def missing(_request: Request, _exc: FileNotFoundError):
        return JSONResponse(status_code=404, content={"detail": "Required document or directory not found"})

    @app.exception_handler(ValueError)
    async def invalid(_request: Request, exc: ValueError):
        # Do not expose parser/driver error strings or secrets in HTTP responses.
        log.warning("Invalid request or configuration: %s", type(exc).__name__)
        return JSONResponse(status_code=400, content={
            "detail": "Check document format, configured limits and local settings."
        })

    @app.exception_handler(PyMongoError)
    async def mongo_error(_request: Request, exc: PyMongoError):
        log.error("MongoDB operation failed: %s", type(exc).__name__)
        if isinstance(exc, ConnectionFailure):
            return JSONResponse(status_code=503, content={
                "detail": "MongoDB Atlas is unreachable. Check the cluster, Network Access IP list and network."
            })
        return JSONResponse(status_code=500, content={"detail": "MongoDB operation failed. Check configuration and permissions."})

    @app.middleware("http")
    async def protect_local_operations(request: Request, call_next):
        # Reject cross-origin browser writes to this local, unauthenticated service.
        if request.method == "POST":
            origin = request.headers.get("origin")
            allowed = {"http://127.0.0.1:8001", "http://localhost:8001", "http://testserver"}
            if origin is not None and origin not in allowed:
                return JSONResponse(status_code=403, content={"detail": "Origin not permitted"})
        try:
            return await call_next(request)
        except Exception as exc:
            log.error("Operation failed: %s", type(exc).__name__)
            return JSONResponse(status_code=500, content={
                "detail": "Operation failed. Check local configuration, provider access and network."
            })

    return app
