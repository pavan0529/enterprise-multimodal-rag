"""File processing to persistent chat across shared Atlas contracts, no paid requests."""
from pathlib import Path
from shutil import copyfile

from fastapi.testclient import TestClient
from llama_index.core.embeddings import MockEmbedding

from ingestion_service.services.ingestion_service import IngestionService
from ingestion_service.services.indexing_service import AtlasIndexer
from ingestion_service.services.visual_pipeline import VisualPipeline
from ingestion_service.services.excel_pipeline import ExcelPipeline
from shared.db.vector_store import make_vector_store
from chat_service.services.chat_service import ChatService
from chat_service.core.application import create_app
from chat_service.models.state import AnswerDraft
from tests.helpers import FakeClassifier, FakeParser, settings_for
from tests.test_atlas_contract import FakeClient
from tests.test_chat import FakeCollection as HistoryCollection, Gateway
from tests.test_chat_retrieval import SearchCollection


class SharedAtlas(FakeClient):
    def __init__(self):
        super().__init__()
        self.admin = self

    def command(self, operation):
        assert operation == "ping"
        return {"ok": 1}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def test_ingestion_to_chat_mixed_sources_with_persisted_history(tmp_path, project_root):
    config = settings_for(tmp_path)
    documents = tmp_path / "documents"
    documents.mkdir()
    fixtures = project_root / "data" / "documents"
    for name in ["techchefz_company_overview.pdf", "techchefz_sample_revenue.xlsx"]:
        copyfile(fixtures / name, documents / name)

    atlas = SharedAtlas()
    db = atlas[config.database]
    db.collections[config.vector_collection] = SearchCollection()
    db.collections[config.conversation_collection] = HistoryCollection()
    indexer = AtlasIndexer(atlas, config)
    indexer._store = make_vector_store(atlas, config, atlas)
    indexer._embedding = MockEmbedding(embed_dim=384)

    parser = FakeParser()
    ingester = IngestionService(config, VisualPipeline(config, FakeClassifier({"page_0002.png"}), parser),
                                ExcelPipeline(config, parser), indexer)
    results = ingester.run(documents)
    assert [r.status for r in results] == ["complete", "complete"]
    assert sum(r.units for r in results) == 3
    assert db[config.conversation_collection].rows == []
    vector_count = len(db[config.vector_collection].documents)

    gateway = Gateway()
    gateway.draft = AnswerDraft(status="answered", answer="Company overview [1]; synthetic revenue values [2].")
    chat = ChatService(config, connector=lambda _: atlas, gateway_factory=lambda _: gateway)
    chat.embeddings._embedding = MockEmbedding(embed_dim=384)
    with TestClient(create_app(config, chat)) as client:
        response = client.post("/chat", json={"user_id": "demo", "message": "Company overview and sample revenue"})
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["status"] == "answered"
        visual, excel = payload["source_nodes"]
        assert visual["file_name"] == "techchefz_company_overview.pdf"
        assert visual["page_number"] == 2 and visual["screenshot_available"]
        assert excel["file_name"] == "techchefz_sample_revenue.xlsx"
        assert excel["sheet_name"] == "Revenue"
        q4 = next(row for row in excel["row_data"] if any(cell["value"] == "Q4" for cell in row["cells"]))
        assert any(cell["value"] == 150 for cell in q4["cells"])
        assert client.get("/history/demo").json()["turns"][0]["answer"] == payload["answer"]

    # Chat writes only its own collection, preserving all knowledge vectors.
    assert len(db[config.vector_collection].documents) == vector_count
    assert len(db[config.conversation_collection].rows) == 1
