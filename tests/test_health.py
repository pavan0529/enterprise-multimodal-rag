import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from fastapi.testclient import TestClient
from chat_service.services.health_service import health_status
from chat_service.core.application import create_app
from tests.helpers import settings_for


class FakeCollection:
    def __init__(self, count, ready):
        self.count, self.ready = count, ready
    def count_documents(self, query):
        return self.count
    def list_search_indexes(self, name):
        return [{"queryable": self.ready}]


class FakeClient:
    def __init__(self, count=0, ready=False):
        self.collection = FakeCollection(count, ready)
        self.admin = self
    def command(self, command):
        return {"ok": 1}
    def __getitem__(self, key):
        return self if key == "test_rag" else self.collection
    def __enter__(self):
        return self
    def __exit__(self, *_):
        return False


class HealthTests(unittest.TestCase):
    def test_empty_vectors_not_ready(self):
        code, result = health_status(settings_for(Path(".")), lambda _: FakeClient())
        self.assertEqual(code, 200)
        self.assertFalse(result["vectors_available"])
        self.assertFalse(result["ready_for_retrieval"])

    def test_vectors_and_index_queryable(self):
        code, result = health_status(settings_for(Path(".")), lambda _: FakeClient(7, True))
        self.assertEqual(code, 200)
        self.assertTrue(result["ready_for_retrieval"])
        self.assertEqual(result["vector_count"], 7)

    def test_database_unavailable(self):
        def fail(_):
            raise RuntimeError("internal secret")
        code, result = health_status(settings_for(Path(".")), fail)
        self.assertEqual(code, 503)
        self.assertFalse(result["database_connected"])
        self.assertNotIn("internal secret", str(result))

    def test_endpoint_and_screenshot_mount(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            app = create_app(settings_for(root))
            sample = root / "screenshots" / "page_0001.png"
            sample.write_bytes(b"fixture")
            with patch("chat_service.api.v1.health.health_status",
                       return_value=(200, {"status": "healthy", "database_connected": True,
                           "vectors_available": True, "vector_count": 7, "index_queryable": True,
                           "ready_for_retrieval": True})):
                with TestClient(app) as client:
                    self.assertEqual(client.get("/health").status_code, 200)
                    self.assertEqual(client.get("/screenshots/page_0001.png").content, b"fixture")
                    self.assertEqual(client.get("/chat").status_code, 405)
