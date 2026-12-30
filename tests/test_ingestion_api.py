"""HTTP API contracts using local fixtures and provider/database doubles."""
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError

from ingestion_service.core.application import create_app
from ingestion_service.models.document import IngestionResult
import ingestion_service.services.api_service as operations
from tests.helpers import settings_for


@pytest.fixture
def api(tmp_path):
    root = tmp_path / "documents"
    root.mkdir()
    (root / "report.pdf").write_bytes(b"pdf-fixture")
    (root / "numbers.xlsx").write_bytes(b"xlsx-fixture")
    (root / "ignored.txt").write_bytes(b"ignore")
    app = create_app(settings_for(tmp_path))
    with TestClient(app) as client:
        yield client, app


class Client:
    @property
    def admin(self): return self
    def command(self, name): assert name == "ping"; return {"ok": 1}
    def __enter__(self): return self
    def __exit__(self, *args): return False


def test_plan_without_atlas_or_provider_calls(api, monkeypatch):
    client, _ = api
    def fail(*args, **kwargs): raise AssertionError("Unexpected call")
    monkeypatch.setattr(operations, "connect", fail)
    monkeypatch.setattr(operations, "LlamaParser", fail)
    response = client.get("/plan")
    assert response.status_code == 200
    assert [(item["file"], item["pipeline"]) for item in response.json()] == [
        ("numbers.xlsx", "excel"), ("report.pdf", "visual")]
    assert len(client.get("/plan", params={"file": "report.pdf"}).json()) == 1
    assert client.get("/plan", params={"file": "../.env"}).status_code == 404
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    assert set(schema["paths"]) == {"/health", "/retrieve"}
    assert set(schema["components"]["schemas"]["RetrieveRequest"]["properties"]) == {"question"}
    # Internal endpoints remain callable even though omitted from OpenAPI.
    _, app = api
    monkeypatch.setattr(app.state.operations, "status",
                        lambda files: [{"file_name": "report.pdf", "status": "already_indexed"}])
    assert client.get("/status").json() == [
        {"file_name": "report.pdf", "status": "already_indexed"}]


def test_health_and_atlas_timeout(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr(operations, "connect", lambda _: Client())
    assert client.get("/health").json()["atlas_connected"] is True
    def fail(_):
        raise ServerSelectionTimeoutError("mongodb+srv://secret:password@example")
    monkeypatch.setattr(operations, "connect", fail)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["atlas_connected"] is False
    response = client.post("/retrieve", json={"question": "company"})
    assert response.status_code == 503
    assert "password" not in response.text


def test_retrieve_validates_and_returns_source_metadata(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr(operations, "connect", lambda _: Client())
    seen = []
    class Reader:
        def __init__(self, *args): pass
        def retrieve(self, question, top_k):
            seen.append((question, top_k))
            return [{"score": 0.92, "text": "Noida", "metadata": {"page_number": 2}}]
        def close(self): seen.append("closed")
    monkeypatch.setattr(operations, "AtlasIndexer", Reader)
    response = client.post("/retrieve", json={"question": "Headquarters?"})
    assert response.status_code == 200
    assert seen == [("Headquarters?", 5), "closed"]
    seen.clear()
    response = client.post("/retrieve", json={"question": "Headquarters?", "top_k": 3})
    assert response.status_code == 200
    assert response.json()[0]["metadata"]["page_number"] == 2
    assert seen == [("Headquarters?", 3), "closed"]
    assert client.post("/retrieve", json={"question": " ", "top_k": 3}).status_code == 422
    assert client.post("/retrieve", json={"question": "x", "top_k": 21}).status_code == 422


def test_ingest_passes_selected_files_and_components(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr(operations, "connect", lambda _: Client())
    class Indexer:
        def __init__(self, *args): pass
        def close(self): pass
    monkeypatch.setattr(operations, "AtlasIndexer", Indexer)
    monkeypatch.setattr(operations, "LlamaParser", lambda *args: SimpleNamespace(close=lambda: None))
    seen = []
    monkeypatch.setattr(operations, "ClaudeClassifier", lambda *args: seen.append("classifier") or SimpleNamespace(close=lambda: None))
    class Service:
        def __init__(self, settings, visual, excel, indexer):
            assert isinstance(visual, operations.VisualPipeline)
            assert isinstance(excel, operations.ExcelPipeline)
            seen.append(visual.classifier)
        def run(self, root, paths):
            seen.append([p.name for p in paths])
            return [IngestionResult(p.name, "complete", 1, 1) for p in paths]
    monkeypatch.setattr(operations, "IngestionService", Service)
    response = client.post("/ingest", json={"files": ["numbers.xlsx"]})
    assert response.status_code == 200
    assert response.json()[0]["vectors"] == 1
    assert seen == [None, ["numbers.xlsx"]]
    response = client.post("/ingest", json={"files": ["report.pdf"]})
    assert response.status_code == 200
    assert seen[2] == "classifier"
    assert seen[-1] == ["report.pdf"]
    assert client.post("/ingest").status_code == 422


def test_write_conflict_and_index_creation(api, monkeypatch):
    client, app = api
    monkeypatch.setattr(operations, "connect", lambda _: Client())
    monkeypatch.setattr(operations, "ensure_search_index",
                        lambda *_: {"name": "idx", "created": False, "queryable": True})
    assert client.post("/init-index").json()["queryable"] is True
    with app.state.operations._exclusive_write():
        assert client.post("/ingest", json={}).status_code == 409
        assert client.post("/init-index").status_code == 409
    assert client.post("/init-index", headers={"Origin": "https://evil.example"}).status_code == 403


def test_failed_batch_uses_multi_status(api, monkeypatch):
    client, app = api
    monkeypatch.setattr(app.state.operations, "ingest",
                        lambda *_: [{"file_name": "report.pdf", "status": "failed",
                                     "units": 0, "vectors": 0, "detail": "ValueError"}])
    response = client.post("/ingest", json={})
    assert response.status_code == 207
    assert response.json()[0]["status"] == "failed"
