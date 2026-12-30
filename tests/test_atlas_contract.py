"""Real LlamaIndex vector-store adapter with an in-memory driver double.
No Atlas connection or model download is made.
"""
import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from ingestion_service.models.document import KnowledgeUnit
from ingestion_service.services.indexing_service import AtlasIndexer
from ingestion_service.utils.files import describe
from ingestion_service.utils.vector_store import make_vector_store
from tests.helpers import settings_for


def lookup(doc, path):
    for key in path.split("."):
        doc = doc.get(key) if isinstance(doc, dict) else None
    return doc


def matches(doc, query):
    for key, expected in query.items():
        value = lookup(doc, key)
        if isinstance(expected, dict) and "$ne" in expected:
            if value == expected["$ne"]:
                return False
        elif value != expected:
            return False
    return True


class FakeCollection:
    def __init__(self):
        self.documents = []
    def insert_many(self, entries, **kwargs):
        self.documents.extend(deepcopy(entries))
    def count_documents(self, query):
        return sum(matches(doc, query) for doc in self.documents)
    def delete_many(self, query):
        self.documents = [doc for doc in self.documents if not matches(doc, query)]
    def find_one(self, query, *args):
        return next((doc for doc in self.documents if matches(doc, query)), None)
    def find(self, query, *args):
        return [doc for doc in self.documents if matches(doc, query)]
    def replace_one(self, query, replacement, upsert=False):
        self.delete_many(query)
        self.documents.append(deepcopy(replacement))


class FakeDB:
    def __init__(self):
        self.collections = {}
    def __getitem__(self, name):
        return self.collections.setdefault(name, FakeCollection())
    def list_collection_names(self):
        return list(self.collections)
    def create_collection(self, name):
        return self[name]


class FakeClient:
    def __init__(self):
        self.databases = {}
    def __getitem__(self, name):
        return self.databases.setdefault(name, FakeDB())


@unittest.skipUnless(importlib.util.find_spec("llama_index"), "Requires installed LlamaIndex dependencies")
class AtlasContractTests(unittest.TestCase):
    def test_real_adapter_vector_serialization_and_manifest(self):
        from llama_index.core.embeddings import MockEmbedding
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "data.xlsx"
            path.write_bytes(b"fixture")
            config = settings_for(root)
            client = FakeClient()
            indexer = AtlasIndexer(client, config)
            indexer._store = make_vector_store(client, config, client)
            indexer._embedding = MockEmbedding(embed_dim=384)
            source = describe(path, root, 20)
            unit = KnowledgeUnit("Quarter one revenue is 100.", {
                "file_id": source.file_id, "source_path": source.logical_name,
                "source_type": "excel", "sheet_name": "Revenue", "screenshot_url": None,
                "row_data": [{"row_number": 2, "cells": [{"column": "B", "value": 100}]}]
            })
            self.assertEqual(indexer.publish(source, [unit]), 1)
            self.assertTrue(indexer.completed(source))
            stored = client[config.database][config.vector_collection].documents[0]
            self.assertEqual(len(stored["embedding"]), 384)
            self.assertEqual(stored["metadata"]["sheet_name"], "Revenue")
            self.assertEqual(stored["metadata"]["row_data"][0]["cells"][0]["value"], 100)
            self.assertIsNone(stored["metadata"]["screenshot_url"])
            self.assertEqual(client[config.database][config.manifest_collection].documents[0]["vector_count"], 1)
            self.assertEqual(set(client[config.database].list_collection_names()),
                             {config.vector_collection, config.manifest_collection})
