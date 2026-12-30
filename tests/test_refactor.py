"""Regression tests for project layout and compatibility with existing vectors."""
from dataclasses import replace
from pathlib import Path
import ast
import pymupdf
from shared.core.config import ROOT
from ingestion_service.services.ingestion_service import IngestionService
from tests.helpers import settings_for


def test_stable_document_ids(project_root):
    # Known fingerprints of the fixed regression fixtures.
    expected = {
        "annual_revenue.xlsx": "e9bf95b3aae0a537a79258a52522896ebff7c600d44f995cafd8ba9f17bc8ec4",
        "business_strategy.pptx": "a42bd170526bb0370ddf3fbdfa20e227947af486687bcd16f1d54d2a4f8f0980",
        "company_overview.pdf": "2ebaad3a25790f60a7b167baf41021ffa94fcc900433398a7baaccb993e5238f",
        "employee_policy.docx": "bc9c66ca50df2773a7a05d6d4b8964438ee92355f3423905755f967ed4cfa8ae",
    }

    class ExistingManifest:
        def __init__(self):
            self.seen = {}

        def completed(self, source):
            self.seen[source.logical_name] = source.file_id
            return True

    settings = replace(settings_for(project_root / "data"), dpi=150)
    indexer = ExistingManifest()
    results = IngestionService(settings, None, None, indexer).run(project_root / "tests" / "test_data" / "documents")
    assert indexer.seen == expected
    assert all(result.status == "skipped" for result in results)


def test_project_layout_and_small_entrypoints(project_root):
    assert ROOT == project_root
    for name in ("ingestion_service", "chat_service"):
        service = project_root / name
        assert all((service / folder).is_dir() for folder in ("api", "core", "schemas", "services"))
        assert len((service / "main.py").read_text().splitlines()) <= 10
    assert all((project_root / "ingestion_service" / name).is_dir()
               for name in ("models", "prompts", "tools", "utils"))
    assert not (project_root / "app").exists()
    assert not (project_root / "run.py").exists()


def test_service_boundary(project_root):
    for service, other in (("chat_service", "ingestion_service"), ("ingestion_service", "chat_service")):
        for file in (project_root / service).rglob("*.py"):
            for node in ast.walk(ast.parse(file.read_text())):
                if isinstance(node, ast.ImportFrom) and node.module:
                    assert not node.module.startswith(other)
                if isinstance(node, ast.Import):
                    assert all(not alias.name.startswith(other) for alias in node.names)
    dockerfile = (project_root / "Dockerfile").read_text()
    assert "COPY chat_service" in dockerfile
    assert "COPY ingestion_service" not in dockerfile


def test_dummy_pdf_fixture(dummy_pdf):
    with pymupdf.open(dummy_pdf) as doc:
        assert len(doc) == 3
        assert "data engineering" in doc[1].get_text()
        assert not doc[2].get_text().strip()


def test_status_endpoint_reads_manifests_without_processing(project_root, monkeypatch):
    from fastapi.testclient import TestClient
    from ingestion_service.core.application import create_app
    import ingestion_service.services.api_service as operations

    settings = replace(settings_for(project_root / "tests" / "test_data"), dpi=150)

    class Client:
        @property
        def admin(self): return self
        def command(self, name): return {"ok": 1}
        def __enter__(self): return self
        def __exit__(self, *args): return False

    class Reader:
        def __init__(self, *args): pass
        def is_complete(self, source): return True
        def close(self): pass

    monkeypatch.setattr(operations, "connect", lambda _: Client())
    monkeypatch.setattr(operations, "AtlasIndexer", Reader)
    with TestClient(create_app(settings)) as client:
        response = client.get("/status")
    assert response.status_code == 200
    output = response.json()
    assert len(output) == 4
    assert all(x["status"] == "already_indexed" for x in output)
