import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import pymupdf as fitz
from tests.helpers import settings_for, FakeClassifier, FakeParser
from ingestion_service.services.visual_pipeline import VisualPipeline
from ingestion_service.utils.files import describe
from ingestion_service.utils.document_converter import convert_to_pdf


class VisualTests(unittest.TestCase):
    def test_preserve_original_page_and_filter_rejected(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            pdf = root / "example.pdf"
            doc = fitz.open()
            doc.new_page()
            doc.new_page().insert_text((40, 60), "Useful facts")
            doc.new_page()
            doc.save(pdf)
            doc.close()
            source = describe(pdf, root, 20)
            classifier = FakeClassifier({"page_0002.png"})
            parser = FakeParser()
            units = VisualPipeline(settings_for(root), classifier, parser).process(source)
            self.assertEqual(len(classifier.calls), 3)
            self.assertEqual(len(parser.calls), 1)
            self.assertEqual(len(units), 1)
            self.assertEqual(units[0].metadata["page_number"], 2)
            self.assertTrue(units[0].metadata["screenshot_url"].endswith("/page_0002.png"))
            self.assertEqual([p.name for p in (root / "screenshots" / source.file_id).glob("*.png")], ["page_0002.png"])

    def test_pdf_passthrough(self):
        self.assertEqual(convert_to_pdf(Path("test.pdf"), Path("later.pdf")), Path("test.pdf"))

    def test_reject_excel_in_visual_converter(self):
        with self.assertRaises(ValueError):
            convert_to_pdf(Path("test.xlsx"), Path("test.pdf"))

    def test_page_limit_avoids_provider_calls(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            pdf = root / "large.pdf"
            doc = fitz.open()
            doc.new_page()
            doc.new_page()
            doc.save(pdf)
            doc.close()
            classifier, parser = FakeClassifier(set()), FakeParser()
            with self.assertRaises(ValueError):
                VisualPipeline(settings_for(root, max_pdf_pages=1), classifier, parser).process(describe(pdf, root, 20))
            self.assertEqual(classifier.calls, [])
            self.assertEqual(parser.calls, [])
