from dataclasses import replace
from pathlib import Path
from shared.core.config import Settings


def settings_for(root: Path, **changes):
    base = Settings(mongo_uri="mongodb://fake", anthropic_key="fake", llama_key="fake",
                    database="test_rag", vector_collection="vectors", manifest_collection="manifest",
                    vector_index="idx", claude_model="claude-haiku-5-5", visual_tier="cost_effective",
                    excel_tier="cost_effective", embedding_model="BAAI/bge-small-en-v1.5",
                    screenshot_base_url="http://localhost:8000/screenshots", data_dir=root, dpi=72)
    return replace(base, **changes)


class FakeParser:
    def __init__(self):
        self.calls = []

    def markdown(self, path, tier, spreadsheet=False, cache_material=None):
        self.calls.append((path.name, tier, spreadsheet))
        if spreadsheet:
            from openpyxl import load_workbook
            workbook = load_workbook(path, data_only=True)
            try:
                return "\n".join(" | ".join("" if v is None else str(v) for v in row)
                                 for row in workbook.active.values)
            finally:
                workbook.close()
        return "Useful source " + path.name


class FakeClassifier:
    def __init__(self, accepted):
        self.accepted = accepted
        self.calls = []

    def useful(self, path):
        self.calls.append(path.name)
        return path.name in self.accepted


class FakeIndexer:
    def __init__(self):
        self.records = {}

    def completed(self, source):
        return source.file_id in self.records

    def publish(self, source, units):
        self.records[source.file_id] = units
        return len(units)
