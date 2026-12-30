"""Parse XLSX sheet batches via LlamaCloud, retaining exact cell/row provenance.
The temporary workbook is a structured, values-only slice, never a screenshot.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import load_workbook
from ingestion_service.tools.excel_tool import sheet_batches, write_batch
from ingestion_service.models.document import KnowledgeUnit
from ingestion_service.utils.files import base_metadata


class ExcelPipeline:
    def __init__(self, settings, parser):
        self.settings = settings
        self.parser = parser

    def process(self, source):
        values = load_workbook(source.path, data_only=True, read_only=False)
        formulas = load_workbook(source.path, data_only=False, read_only=False)
        result = []
        try:
            with TemporaryDirectory(prefix="excel_parse_") as temporary:
                for sheet in values.worksheets:
                    batches = sheet_batches(sheet, formulas[sheet.title], self.settings.max_excel_rows,
                                            self.settings.max_excel_columns, self.settings.excel_batch_rows)
                    first_row = None
                    for index, rows in enumerate(batches, 1):
                        file = Path(temporary) / "sheet_batch.xlsx"
                        if first_row is None:
                            first_row = rows[0]
                        header = first_row if index > 1 else None
                        write_batch(file, sheet.title, rows, header)
                        material = json.dumps({"sheet": sheet.title, "rows": rows, "header": header},
                                              sort_keys=True, ensure_ascii=False).encode()
                        markdown = self.parser.markdown(file, self.settings.excel_tier, spreadsheet=True,
                                                        cache_material=material)
                        metadata = {**base_metadata(source), "source_type": "excel",
                                    "sheet_name": sheet.title, "screenshot_url": None,
                                    "row_start": rows[0]["row_number"], "row_end": rows[-1]["row_number"],
                                    "row_data": rows, "header_context": header, "batch_number": index}
                        text = f"Workbook: {source.path.name} | Sheet: {sheet.title} | Rows: {metadata['row_start']}-{metadata['row_end']}\n\n{markdown}"
                        result.append(KnowledgeUnit(text, metadata))
        finally:
            values.close()
            formulas.close()
        return result
