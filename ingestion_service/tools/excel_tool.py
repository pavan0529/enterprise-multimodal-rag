"""Exact spreadsheet cell extraction and safe values-only workbook slices."""
from datetime import date, datetime, time, timedelta
from openpyxl import Workbook


def json_safe(value):
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    return value


def sheet_batches(values, formulas, max_rows, max_columns, batch_size):
    if max(values.max_row, formulas.max_row) > max_rows:
        raise ValueError(f"Sheet {values.title} exceeds row limit")
    if max(values.max_column, formulas.max_column) > max_columns:
        raise ValueError(f"Sheet {values.title} exceeds column limit")
    rows = []
    for row_number, (raw_row, formula_row) in enumerate(zip(values.iter_rows(), formulas.iter_rows()), 1):
        cells = []
        for raw, original in zip(raw_row, formula_row):
            if raw.value is None and original.value is None:
                continue
            record = {"column": original.column_letter, "value": json_safe(raw.value)}
            if original.data_type == "f":
                record["formula"] = original.value
                record["value_available"] = raw.value is not None
            if original.data_type == "e" or raw.data_type == "e":
                record["cell_error"] = True
            cells.append(record)
        if cells:
            rows.append({"row_number": row_number, "cells": cells})
    for start in range(0, len(rows), batch_size):
        yield rows[start:start + batch_size]


def write_batch(path, sheet_name, rows, header_context=None):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_name
    # Repeat the first populated row as context for later slices. Its original row
    # number remains separate; it is not duplicated in the raw evidence rows.
    offset = int(header_context is not None)
    if header_context:
        for cell in header_context["cells"]:
            if cell["value"] is not None:
                target = sheet[f"{cell['column']}1"]
                target.value = cell["value"]
                if isinstance(cell["value"], str):
                    target.data_type = "s"
    for item in rows:
        for cell in item["cells"]:
            value = cell["value"]
            if value is None:
                value = "[formula result unavailable]" if cell.get("formula") else None
            if value is not None:
                target = sheet[f"{cell['column']}{item['row_number'] - rows[0]['row_number'] + 1 + offset}"]
                target.value = value
                # Values are untrusted data, not executable spreadsheet formulas.
                if isinstance(value, str):
                    target.data_type = "s"
    workbook.save(path)
    workbook.close()

