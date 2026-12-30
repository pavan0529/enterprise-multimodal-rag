"""Offline tests for bounded ingestion and provider/cache isolation."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Lock, get_ident
import unittest

from ingestion_service.models.document import KnowledgeUnit
from ingestion_service.services.ingestion_service import IngestionService
from ingestion_service.utils.cache import ResponseCache
from ingestion_service.utils.worker_client import WorkerClient
from tests.helpers import FakeIndexer, settings_for


class ConcurrencyTests(unittest.TestCase):
    def test_two_document_workers_overlap_with_serial_preparation_and_publish(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            paths = [root / name for name in ("visual.pdf", "table.xlsx")]
            for path in paths:
                path.write_bytes(b"document fixture")

            coordinator = get_ident()
            barrier = Barrier(2)
            excel_finished = Event()
            workers = []
            prepared, published = [], []
            test = self

            class Visual:
                def prepare(self, source):
                    test.assertEqual(get_ident(), coordinator)
                    prepared.append(source.logical_name)
                    return ["prepared image"]

                def process_prepared(self, source, pages):
                    test.assertEqual(pages, ["prepared image"])
                    workers.append(get_ident())
                    barrier.wait(timeout=5)
                    test.assertTrue(excel_finished.wait(timeout=5))
                    return [KnowledgeUnit("visual")]

            class Excel:
                def process(self, source):
                    workers.append(get_ident())
                    barrier.wait(timeout=5)
                    excel_finished.set()
                    return [KnowledgeUnit("excel")]

            class Indexer(FakeIndexer):
                def completed(self, source):
                    test.assertEqual(get_ident(), coordinator)
                    return super().completed(source)

                def publish(self, source, units):
                    test.assertEqual(get_ident(), coordinator)
                    published.append(source.logical_name)
                    return super().publish(source, units)

            indexer = Indexer()
            config = settings_for(root, ingestion_max_workers=2)
            service = IngestionService(config, Visual(), Excel(), indexer)
            results = service.run(root, paths)

            self.assertEqual([r.status for r in results], ["complete", "complete"])
            self.assertEqual(len(set(workers)), 2)
            self.assertNotIn(coordinator, workers)
            self.assertEqual(prepared, ["visual.pdf"])
            self.assertEqual(published, ["visual.pdf", "table.xlsx"])
            self.assertEqual([r.file_name for r in results], ["visual.pdf", "table.xlsx"])

            self.assertEqual([r.status for r in service.run(root, paths)], ["skipped", "skipped"])
            self.assertEqual(len(workers), 2)

    def test_failed_worker_does_not_prevent_other_document_publication(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            files = [root / name for name in ("bad.xlsx", "good.xlsx")]
            for file in files:
                file.write_bytes(b"fixture")

            class Excel:
                def process(self, source):
                    if source.path.name == "bad.xlsx":
                        raise ValueError("Invalid workbook")
                    return [KnowledgeUnit("valid")]

            indexer = FakeIndexer()
            service = IngestionService(settings_for(root), None, Excel(), indexer)
            result = service.run(root, files)
            self.assertEqual([r.status for r in result], ["failed", "complete"])
            self.assertEqual(len(indexer.records), 1)

    def test_single_worker_and_duplicate_path_skip(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            file = root / "table.xlsx"
            file.write_bytes(b"fixture")
            calls = []

            class Excel:
                def process(self, source):
                    calls.append(source.logical_name)
                    return [KnowledgeUnit("data")]

            indexer = FakeIndexer()
            service = IngestionService(
                settings_for(root, ingestion_max_workers=1), None, Excel(), indexer)
            result = service.run(root, [file, file])
            self.assertEqual([r.status for r in result], ["complete", "skipped"])
            self.assertEqual(calls, ["table.xlsx"])

    def test_concurrent_identical_cache_requests_share_one_success(self):
        with TemporaryDirectory() as temp:
            cache = ResponseCache(Path(temp))
            start = Barrier(2)
            entered = Event()
            release = Event()
            calls = []

            def remote():
                calls.append("remote")
                entered.set()
                if not release.wait(timeout=5):
                    raise RuntimeError("test timed out")
                return "parsed"

            def request():
                start.wait(timeout=5)
                return cache.get_or_run("parse", b"same", "tier", remote)

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(request)
                second = pool.submit(request)
                release_needed = entered.wait(timeout=5)
                release.set()
                self.assertTrue(release_needed)
                self.assertEqual([first.result(), second.result()], ["parsed", "parsed"])

            self.assertEqual(calls, ["remote"])

    def test_worker_client_is_thread_local_and_closes_all_clients(self):
        start = Barrier(2)
        closed = []
        guard = Lock()

        class SDK:
            def __init__(self):
                self.owner = get_ident()

            def ping(self):
                return self.owner

            def close(self):
                with guard:
                    closed.append(self.owner)

        clients = WorkerClient(SDK)

        def request():
            start.wait(timeout=5)
            owner = clients.ping()
            self.assertEqual(owner, get_ident())
            self.assertEqual(clients.ping(), owner)
            return owner

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(request)
            second = pool.submit(request)
            owners = {first.result(), second.result()}

        self.assertEqual(len(owners), 2)
        clients.close()
        self.assertEqual(set(closed), owners)


if __name__ == "__main__":
    unittest.main()
