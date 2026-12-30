"""Test actual LlamaIndex/Atlas vector adapter and query-engine filters offline."""
from copy import deepcopy

from llama_index.core.embeddings import MockEmbedding

from chat_service.services.retrieval_service import AtlasSearch, EmbeddingProvider
from ingestion_service.models.document import KnowledgeUnit
from ingestion_service.services.indexing_service import AtlasIndexer
from ingestion_service.utils.files import describe
from shared.db.vector_store import make_vector_store
from tests.test_atlas_contract import FakeCollection, FakeClient, lookup
from tests.helpers import settings_for


class SearchCollection(FakeCollection):
    def __init__(self):
        super().__init__()
        self.pipelines = []

    def aggregate(self, pipeline):
        self.pipelines.append(deepcopy(pipeline))
        stage = pipeline[0]["$vectorSearch"]
        assert stage["index"] == "idx"
        assert len(stage["queryVector"]) == 384
        condition = stage.get("filter") or {}

        def matches(document):
            return all(lookup(document, key) == value.get("$eq")
                       for key, value in condition.items())

        return [dict(deepcopy(document), score=0.95)
                for document in self.documents if matches(document)][:stage["limit"]]


def test_real_llamaindex_source_nodes_and_atlas_metadata_filters(tmp_path):
    settings = settings_for(tmp_path)
    client = FakeClient()
    collection = SearchCollection()
    client[settings.database].collections[settings.vector_collection] = collection
    indexer = AtlasIndexer(client, settings)
    indexer._store = make_vector_store(client, settings, client)
    indexer._embedding = MockEmbedding(embed_dim=384)

    raw_rows = [{"row_number": 5, "cells": [{"column": "B", "value": 150}]}]
    for name, meta, text in [
        ("deck.pptx", {"source_type": "visual", "page_number": 2,
                       "screenshot_url": "http://localhost:8000/screenshots/ppt/page_0002.png"},
         "Digital strategy and cloud."),
        ("revenue.xlsx", {"source_type": "excel", "sheet_name": "Revenue",
                          "row_start": 5, "row_end": 5, "row_data": raw_rows, "screenshot_url": None},
         "Q4 sample revenue 150 lakh."),
    ]:
        path = tmp_path / name
        path.write_bytes(b"fixture")
        source = describe(path, tmp_path, 20)
        unit = KnowledgeUnit(text, {"file_name": name, "file_type": path.suffix[1:],
                                    "file_id": source.file_id, "source_path": source.logical_name,
                                    **meta})
        assert indexer.publish(source, [unit]) == 1

    embeddings = EmbeddingProvider(settings)
    embeddings._embedding = MockEmbedding(embed_dim=384)
    with AtlasSearch(client, settings, embeddings) as search:
        visual = search.search("strategy", "visual")
        excel = search.search("Q4 revenue", "excel")
        all_sources = search.search("company")
    assert len(visual) == len(excel) == 1
    assert len(all_sources) == 2
    assert visual[0]["metadata"]["source_type"] == "visual"
    assert visual[0]["metadata"]["page_number"] == 2
    assert excel[0]["metadata"]["row_data"] == raw_rows
    assert excel[0]["metadata"]["sheet_name"] == "Revenue"
    assert collection.pipelines[0][0]["$vectorSearch"]["filter"] == {
        "metadata.source_type": {"$eq": "visual"}}
    assert collection.pipelines[1][0]["$vectorSearch"]["filter"] == {
        "metadata.source_type": {"$eq": "excel"}}
