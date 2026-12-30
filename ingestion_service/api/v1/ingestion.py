"""Ingestion routes; document processing lives in services."""
from typing import Annotated
from fastapi import APIRouter, Depends, Query, Request, Response
from ingestion_service.schemas.ingestion import (
    FileSelection, PlanItem, StatusItem, IngestResult, IndexResult,
    RetrieveRequest, RetrievalHit, HealthResponse
)
from ingestion_service.services.api_service import IngestionOperations

router = APIRouter()


def operations(request: Request) -> IngestionOperations:
    return request.app.state.operations


Ops = Annotated[IngestionOperations, Depends(operations)]
Files = Annotated[list[str] | None, Query(alias="file", description="Repeat for individual relative filenames.")]


@router.get("/health", response_model=HealthResponse)
def health(ops: Ops, response: Response):
    result = ops.health()
    if not result["atlas_connected"]:
        response.status_code = 503
    return result


@router.get("/plan", response_model=list[PlanItem], include_in_schema=False)
def plan(ops: Ops, files: Files = None):
    return ops.plan(files)


@router.get("/status", response_model=list[StatusItem], include_in_schema=False)
def status(ops: Ops, files: Files = None):
    return ops.status(files)


@router.post("/init-index", response_model=IndexResult, include_in_schema=False)
def init_index(ops: Ops):
    return ops.init_index()


@router.post("/ingest", response_model=list[IngestResult], include_in_schema=False)
def ingest(ops: Ops, response: Response, selection: FileSelection):
    results = ops.ingest(selection.files)
    # A completed batch can contain individual failures; expose this at HTTP level too.
    if any(item["status"] == "failed" for item in results):
        response.status_code = 207
    return results


@router.post("/retrieve", response_model=list[RetrievalHit])
def retrieve(ops: Ops, query: RetrieveRequest):
    return ops.retrieve(query.question, query.top_k)
