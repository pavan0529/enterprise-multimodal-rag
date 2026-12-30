from pydantic import BaseModel
from typing import Literal


class HealthResponse(BaseModel):
    status: Literal["healthy", "unavailable"]
    database_connected: bool
    vectors_available: bool
    vector_count: int
    index_queryable: bool
    ready_for_retrieval: bool
