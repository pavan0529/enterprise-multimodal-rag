import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import pymupdf as fitz
from openpyxl import Workbook
from ingestion_service.services.ingestion_service import IngestionService
from ingestion_service.services.visual_pipeline import VisualPipeline
from ingestion_service.services.excel_pipeline import ExcelPipeline
from ingestion_service.utils.files import discover, describe
from ingestion_service.utils.cache import ResponseCache
from tests.helpers import settings_for, FakeParser, FakeClassifier, FakeIndexer


class IngestionTests(unittest.TestCase):
    def test_dual_path_and_repeat_skip(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            pdf = fitz.open()
            pdf.new_page().insert_text((20, 50), "Knowledge")
            pdf.save(root / "one.pdf")
            pdf.close()
            book = Workbook()
            book.active.append(["Amount", 123])
            book.save(root / "two.xlsx")
            book.close()
            (root / "ignore.txt").write_text("not supported")
            self.assertEqual(len(discover(root)), 2)
            config = settings_for(root)
            parser = FakeParser()
            indexer = FakeIndexer()
            worker = IngestionService(config, VisualPipeline(config, FakeClassifier({"page_0001.png"}), parser),
                                      ExcelPipeline(config, parser), indexer)
            self.assertEqual([x.status for x in worker.run(root)], ["complete", "complete"])
            self.assertEqual(len(parser.calls), 2)
            self.assertEqual([x.status for x in worker.run(root)], ["skipped", "skipped"])
            self.assertEqual(len(parser.calls), 2)
            metadata = [u.metadata for units in indexer.records.values() for u in units]
            self.assertEqual({x["source_type"] for x in metadata}, {"visual", "excel"})

    def test_cache_identical_content_no_second_call(self):
        with TemporaryDirectory() as temp:
            cache = ResponseCache(Path(temp))
            self.assertEqual(cache.get_or_run("parse", b"x", "tier", lambda: "good"), "good")
            self.assertEqual(cache.get_or_run("parse", b"x", "tier", lambda: self.fail("cache miss")), "good")
            self.assertEqual(cache.get_or_run("parse", b"x", "other", lambda: "new"), "new")

    def test_source_id_changes_when_content_changes(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            file = root / "a.pdf"
            file.write_bytes(b"a")
            first = describe(file, root, 20)
            file.write_bytes(b"b")
            second = describe(file, root, 20)
            self.assertNotEqual(first.file_id, second.file_id)

    def test_failed_document_does_not_publish(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "broken.pdf").write_bytes(b"not PDF")
            indexer = FakeIndexer()
            config = settings_for(root)
            parser = FakeParser()
            worker = IngestionService(config, VisualPipeline(config, FakeClassifier(set()), parser),
                                      ExcelPipeline(config, parser), indexer)
            result = worker.run(root)
            self.assertEqual(result[0].status, "failed")
            self.assertEqual(indexer.records, {})
