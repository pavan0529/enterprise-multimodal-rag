import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import Workbook
from tests.helpers import settings_for, FakeParser
from ingestion_service.services.excel_pipeline import ExcelPipeline
from ingestion_service.utils.files import describe


class ExcelTests(unittest.TestCase):
    def test_sheet_metadata_exact_rows_no_screenshots(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "sales.xlsx"
            book = Workbook()
            sheet = book.active
            sheet.title = "Sales"
            sheet.append(["Product", "Revenue"])
            sheet.append(["A", 100])
            sheet.append(["B", 200])
            sheet.append(["C", "=SUM(B2:B3)"])
            book.create_sheet("Other").append(["Value", 5])
            book.save(path)
            book.close()
            parser = FakeParser()
            units = ExcelPipeline(settings_for(root, excel_batch_rows=2), parser).process(describe(path, root, 20))
            self.assertEqual(len(units), 3)
            self.assertEqual([u.metadata["sheet_name"] for u in units], ["Sales", "Sales", "Other"])
            self.assertTrue(all(u.metadata["screenshot_url"] is None for u in units))
            self.assertTrue(all(call[2] for call in parser.calls))
            row = units[1].metadata["row_data"][1]
            self.assertEqual(row["row_number"], 4)
            cell = row["cells"][1]
            self.assertEqual(cell["formula"], "=SUM(B2:B3)")
            self.assertIsNone(cell["value"])
            self.assertFalse(cell["value_available"])
            self.assertEqual(units[1].metadata["header_context"]["row_number"], 1)
            self.assertFalse((root / "screenshots").exists())

    def test_empty_sheet_no_parser_calls(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "empty.xlsx"
            book = Workbook()
            book.save(path)
            book.close()
            parser = FakeParser()
            self.assertEqual(ExcelPipeline(settings_for(root), parser).process(describe(path, root, 20)), [])
            self.assertEqual(parser.calls, [])
