"""LlamaIndex Query Engine with source-type filters and shared BGE embeddings."""
import asyncio
from contextlib import contextmanager
from threading import Lock

from shared.db.vector_store import make_embedding_model, make_vector_store


class EmbeddingProvider:
    def __init__(self, settings):
        self.settings = settings
        self._embedding = None
        self._lock = Lock()

    @contextmanager
    def use(self):
        # Reuse the CPU model; avoid simultaneous model construction/inference.
        with self._lock:
            if self._embedding is None:
                self._embedding = make_embedding_model(self.settings)
            yield self._embedding


class AtlasSearch:
    def __init__(self, client, settings, embeddings):
        self.client, self.settings, self.embeddings = client, settings, embeddings
        self._async_client = None
        self._index = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self._async_client is not None:
            asyncio.run(self._async_client.close())

    def search(self, query, source_type=None):
        from llama_index.core import VectorStoreIndex
        from llama_index.core.llms import MockLLM
        from llama_index.core.query_engine import RetrieverQueryEngine
        from llama_index.core.response_synthesizers.no_text import NoText
        from llama_index.core.vector_stores import MetadataFilter, MetadataFilters
        from pymongo import AsyncMongoClient

        with self.embeddings.use() as embedding:
            if self._index is None:
                self._async_client = AsyncMongoClient(self.settings.mongo_uri, connect=False,
                                                       serverSelectionTimeoutMS=10000)
                store = make_vector_store(self.client, self.settings, self._async_client)
                self._index = VectorStoreIndex.from_vector_store(store, embed_model=embedding)
            filters = (MetadataFilters(filters=[MetadataFilter(key="source_type", value=source_type)])
                       if source_type else None)
            retriever = self._index.as_retriever(
                similarity_top_k=self.settings.chat_top_k, filters=filters)
            # No LLM call here. The engine exposes NodeWithScore values for Claude synthesis.
            # Explicit NoText avoids the factory's implicit default-LLM resolution.
            engine = RetrieverQueryEngine(retriever=retriever,
                                          response_synthesizer=NoText(llm=MockLLM()))
            response = engine.query(query)
        return [{"node_id": hit.node.node_id, "score": hit.score,
                 "text": hit.node.get_content(), "metadata": dict(hit.node.metadata)}
                for hit in response.source_nodes]
