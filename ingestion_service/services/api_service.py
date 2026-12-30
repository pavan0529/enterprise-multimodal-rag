"""Operations exposed through the ingestion API; no HTTP dependencies."""
from contextlib import contextmanager, ExitStack
from dataclasses import asdict
from threading import Lock
import sys

from shared.db.mongodb import connect
from ingestion_service.utils.files import discover, describe
from ingestion_service.utils.vector_store import ensure_search_index
from ingestion_service.utils.cache import ResponseCache
from ingestion_service.services.indexing_service import AtlasIndexer
from ingestion_service.services.ingestion_service import IngestionService, ingestion_profile
from ingestion_service.services.visual_pipeline import VisualPipeline
from ingestion_service.services.excel_pipeline import ExcelPipeline
from ingestion_service.services.classifier_service import ClaudeClassifier
from ingestion_service.services.parser_service import LlamaParser


class IngestionBusyError(RuntimeError):
    pass


class DocumentSelectionError(ValueError):
    pass


class IngestionOperations:
    def __init__(self, settings):
        self.settings = settings
        self._write_lock = Lock()

    def _select(self, files=None):
        root = (self.settings.data_dir / "documents").resolve()
        paths = discover(root)
        if files:
            candidates = {p.relative_to(root).as_posix(): p for p in paths}
            # Accept Windows relative filenames without allowing arbitrary server paths.
            names = [name.replace("\\", "/") for name in files]
            if any(name not in candidates for name in names):
                raise DocumentSelectionError("One or more selected documents were not found")
            paths = [candidates[name] for name in dict.fromkeys(names)]
        if not paths:
            raise DocumentSelectionError("No supported documents found in data/documents")
        return root, paths

    @contextmanager
    def _client(self):
        with connect(self.settings) as client:
            client.admin.command("ping")
            yield client

    @contextmanager
    def _indexer(self):
        with self._client() as client:
            indexer = AtlasIndexer(client, self.settings)
            try:
                yield indexer
            finally:
                indexer.close()

    @contextmanager
    def _exclusive_write(self):
        if not self._write_lock.acquire(blocking=False):
            raise IngestionBusyError("An ingestion or index update is already running")
        try:
            yield
        finally:
            self._write_lock.release()

    def health(self):
        connected = False
        try:
            with self._client():
                connected = True
        except Exception:
            # Never expose a connection exception containing credentials or hostnames.
            pass
        return {
            "status": "healthy" if connected else "unavailable",
            "atlas_connected": connected,
            "anthropic_key_configured": bool(self.settings.anthropic_key),
            "llama_key_configured": bool(self.settings.llama_key),
            "windows": sys.platform == "win32",
            "note": "Keys are checked for presence only; no AI API requests made."
        }

    def plan(self, files=None):
        root, paths = self._select(files)
        return [{
            "file": p.relative_to(root).as_posix(),
            "pipeline": "excel" if p.suffix.lower() == ".xlsx" else "visual",
            "size_bytes": p.stat().st_size
        } for p in paths]

    def status(self, files=None):
        root, paths = self._select(files)
        profile = ingestion_profile(self.settings)
        with self._indexer() as indexer:
            checks = []
            for path in paths:
                source = describe(path, root, self.settings.max_file_mb, profile)
                complete = indexer.is_complete(source)
                checks.append({
                    "file_name": source.logical_name,
                    "status": "already_indexed" if complete else "needs_ingestion_or_asset_restore"
                })
            return checks

    def init_index(self):
        with self._exclusive_write(), self._client() as client:
            return ensure_search_index(client, self.settings)

    def ingest(self, files=None):
        # Run in one local server process; only one writer may act at a time.
        with self._exclusive_write():
            root, paths = self._select(files)
            if sys.platform != "win32" and any(p.suffix.lower() in {".docx", ".pptx"} for p in paths):
                raise ValueError("DOCX/PPTX conversion requires Windows with desktop Office installed")
            self.settings.require("llama_key")
            visual_files = any(p.suffix.lower() != ".xlsx" for p in paths)
            if visual_files:
                self.settings.require("anthropic_key")
            with self._indexer() as indexer, ExitStack() as providers:
                cache = ResponseCache(self.settings.data_dir / "cache")
                cloud = LlamaParser(self.settings, cache)
                providers.callback(cloud.close)
                classifier = ClaudeClassifier(self.settings, cache) if visual_files else None
                if classifier is not None:
                    providers.callback(classifier.close)
                service = IngestionService(
                    self.settings,
                    VisualPipeline(self.settings, classifier, cloud),
                    ExcelPipeline(self.settings, cloud),
                    indexer
                )
                return [asdict(result) for result in service.run(root, paths)]

    def retrieve(self, question, top_k=5):
        with self._indexer() as indexer:
            return indexer.retrieve(question, top_k)
