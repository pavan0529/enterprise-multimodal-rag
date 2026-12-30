from collections import deque
from concurrent.futures import ThreadPoolExecutor
import json
import logging

from ingestion_service.models.document import IngestionResult
from ingestion_service.utils.files import describe, discover

log = logging.getLogger(__name__)


def ingestion_profile(settings):
    # Worker count is not part of the content fingerprint.
    return json.dumps({
        "pipeline": 1, "claude_model": settings.claude_model,
        "visual_tier": settings.visual_tier, "excel_tier": settings.excel_tier,
        "embedding": settings.embedding_model, "dpi": settings.dpi,
        "chunk_size": settings.chunk_size, "overlap": settings.chunk_overlap,
        "batch_rows": settings.excel_batch_rows,
        "screenshot_base_url": settings.screenshot_base_url,
        }, sort_keys=True)


class IngestionService:
    def __init__(self, settings, visual, excel, indexer):
        self.settings, self.visual, self.excel, self.indexer = settings, visual, excel, indexer

    @staticmethod
    def _failure(path, exc):
        # Avoid logging raw API response bodies, tokens or MongoDB URI.
        detail = type(exc).__name__
        if isinstance(exc, (ValueError, FileNotFoundError, RuntimeError)):
            if type(exc).__module__ == "builtins":
                lines = str(exc).splitlines()
                if lines:
                    detail += ": " + lines[0][:200]
        log.error("Failed %s (%s)", path.name, type(exc).__name__)
        return IngestionResult(path.name, "failed", detail=detail)

    def run(self, root, paths=None):
        paths = list(paths) if paths is not None else discover(root)
        results = [None] * len(paths)
        profile = ingestion_profile(self.settings)
        workers = self.settings.ingestion_max_workers
        pending = deque()

        def finish_one():
            # Embedding, manifest updates and publishing always run here,
            # on the coordinator thread, never in the document worker pool.
            position, path, source, future = pending.popleft()
            try:
                units = future.result()
                count = self.indexer.publish(source, units)
                results[position] = IngestionResult(
                    source.logical_name, "complete", len(units), count)
                log.info("Indexed %s: %d units, %d vectors", path.name, len(units), count)
            except Exception as exc:
                results[position] = self._failure(path, exc)

        log.info("Ingestion started: %d documents, max_workers=%d", len(paths), workers)
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="ingest") as pool:
            for position, path in enumerate(paths):
                try:
                    source = describe(path, root, self.settings.max_file_mb, profile)
                    # A repeated path must wait for its earlier publication.
                    # This also protects screenshot paths from concurrent writes.
                    while any(job[2].logical_name == source.logical_name for job in pending):
                        finish_one()

                    if self.indexer.completed(source):
                        results[position] = IngestionResult(
                            source.logical_name, "skipped", detail="already indexed")
                        continue

                    # Bound both active work and queued document data.
                    if len(pending) >= workers:
                        finish_one()

                    if source.file_type == "xlsx":
                        future = pool.submit(self.excel.process, source)
                    else:
                        # Office COM and PyMuPDF stay on the coordinator.
                        pages = self.visual.prepare(source)
                        future = pool.submit(self.visual.process_prepared, source, pages)
                    pending.append((position, path, source, future))
                except Exception as exc:
                    results[position] = self._failure(path, exc)

            while pending:
                finish_one()

        return results
