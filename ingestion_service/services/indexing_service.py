import asyncio
import hashlib
import json
from datetime import datetime, timezone

from shared.db.mongodb import vector_collection
from ingestion_service.utils.vector_store import make_vector_store, make_embedding_model


def build_nodes(units, settings):
    """Chunk each knowledge unit independently: visual chunks never cross pages."""
    from llama_index.core.node_parser import SentenceSplitter
    from llama_index.core.schema import TextNode
    splitter = SentenceSplitter(chunk_size=settings.chunk_size, chunk_overlap=settings.chunk_overlap)
    nodes = []
    for unit_index, unit in enumerate(units):
        metadata = dict(unit.metadata)
        # A huge cell can otherwise exceed BSON limits after node serialization.
        if len(json.dumps(metadata, ensure_ascii=False).encode("utf-8")) > 1_000_000:
            raise ValueError("Source metadata exceeds 1 MB. Reduce EXCEL_BATCH_ROWS or cell sizes.")
        for chunk_index, chunk in enumerate(splitter.split_text(unit.text)):
            identity = f"{metadata['file_id']}:{unit_index}:{chunk_index}"
            chunk_meta = {**metadata, "chunk_number": chunk_index + 1}
            nodes.append(TextNode(
                id_=hashlib.sha256(identity.encode()).hexdigest(), text=chunk,
                metadata=chunk_meta,
                excluded_embed_metadata_keys=list(chunk_meta),
                excluded_llm_metadata_keys=["row_data", "header_context", "checksum", "screenshot_path"],
            ))
    return nodes


class AtlasIndexer:
    """Single-worker, idempotent writes. Manifests belong only to ingestion."""
    def __init__(self, client, settings):
        self.client = client
        self.settings = settings
        self.collection = vector_collection(client, settings)
        self.manifests = client[settings.database][settings.manifest_collection]
        self._store = self._embedding = self._async_client = None

    def _services(self):
        if self._store is None:
            from pymongo import AsyncMongoClient
            self._async_client = AsyncMongoClient(self.settings.mongo_uri, connect=False,
                                                   serverSelectionTimeoutMS=10000)
            self._store = make_vector_store(self.client, self.settings, self._async_client)
            self._embedding = make_embedding_model(self.settings)
        return self._store, self._embedding

    def close(self):
        if self._async_client is not None:
            asyncio.run(self._async_client.close())
            self._async_client = None

    def _remove_superseded(self, source):
        self.collection.delete_many({"metadata.source_path": source.logical_name,
                                     "metadata.file_id": {"$ne": source.file_id}})

    def is_complete(self, source):
        """Read-only migration readiness check: manifest, vector count and assets."""
        record = self.manifests.find_one({"_id": source.logical_name, "file_id": source.file_id,
                                          "status": "complete"})
        if not record:
            return False
        query = {"metadata.file_id": source.file_id}
        if self.collection.count_documents(query) != record["vector_count"]:
            return False
        for row in self.collection.find({**query, "metadata.source_type": "visual"},
                                        {"metadata.screenshot_path": 1}):
            path = row.get("metadata", {}).get("screenshot_path")
            if not path or not (self.settings.data_dir / "screenshots" / path).is_file():
                return False
        return True

    def completed(self, source):
        if not self.is_complete(source):
            return False
        self._remove_superseded(source)
        return True

    def publish(self, source, units):
        from llama_index.core import StorageContext, VectorStoreIndex
        nodes = build_nodes(units, self.settings)
        if units and not nodes:
            raise RuntimeError("No chunks generated from nonempty document")
        query = {"metadata.file_id": source.file_id}
        # Clean only the current file/version on a retry; no collection-wide deletion.
        self.collection.delete_many(query)
        try:
            if nodes:
                store, embedding = self._services()
                VectorStoreIndex(nodes=nodes, embed_model=embedding,
                                 storage_context=StorageContext.from_defaults(vector_store=store))
            count = self.collection.count_documents(query)
            if count != len(nodes):
                raise RuntimeError("Atlas vector count does not match generated node count")
            self.manifests.replace_one({"_id": source.logical_name}, {
                "_id": source.logical_name, "file_id": source.file_id,
                "checksum": source.checksum, "status": "complete", "vector_count": count,
                "unit_count": len(units), "updated_at": datetime.now(timezone.utc),
            }, upsert=True)
        except Exception:
            # Do not remove older versions when the new one fails.
            self.collection.delete_many(query)
            raise
        self._remove_superseded(source)
        return count

    def retrieve(self, question, top_k=5):
        from llama_index.core import VectorStoreIndex
        store, embedding = self._services()
        index = VectorStoreIndex.from_vector_store(store, embed_model=embedding)
        retriever = index.as_retriever(similarity_top_k=top_k)
        return [{"score": hit.score, "text": hit.node.get_content(),
                 "metadata": hit.node.metadata} for hit in retriever.retrieve(question)]
