import importlib.util
import unittest
from pathlib import Path
from shared.db.mongodb import vector_index_definition
from ingestion_service.models.document import KnowledgeUnit
from ingestion_service.services.indexing_service import build_nodes
from tests.helpers import settings_for


class IndexDefinitionTests(unittest.TestCase):
    def test_dimension_matches_bge(self):
        definition = vector_index_definition(settings_for(Path(".")))
        self.assertEqual(definition["fields"][0]["numDimensions"], 384)
        self.assertEqual(definition["fields"][0]["path"], "embedding")

    @unittest.skipUnless(importlib.util.find_spec("llama_index"), "LlamaIndex dependencies not installed")
    def test_nodes_preserve_citation_and_exclude_raw_rows_from_embedding(self):
        config = settings_for(Path("."))
        unit = KnowledgeUnit("Revenue for Q1 is 100 lakh.", {"file_id": "abc", "source_type": "excel",
                             "sheet_name": "Sales", "screenshot_url": None,
                             "row_data": [{"row_number": 2, "cells": [{"column":"B","value":100}]}]})
        nodes = build_nodes([unit], config)
        self.assertEqual(len(nodes), 1)
        self.assertEqual(nodes[0].metadata["sheet_name"], "Sales")
        self.assertIn("row_data", nodes[0].excluded_embed_metadata_keys)
        self.assertEqual(nodes[0].node_id, build_nodes([unit], config)[0].node_id)
