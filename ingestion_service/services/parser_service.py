"""LlamaParse v2 SDK integration; remote calls only for selected knowledge."""
from pathlib import Path
from ingestion_service.utils.worker_client import WorkerClient


class LlamaParser:
    def __init__(self, settings, cache):
        settings.require("llama_key")
        from llama_cloud import LlamaCloud
        self.client = WorkerClient(lambda: LlamaCloud(api_key=settings.llama_key, max_retries=0, timeout=300))
        self.cache = cache

    def close(self):
        self.client.close()

    def markdown(self, path: Path, tier: str, spreadsheet=False, cache_material=None):
        options = {"markdown": {"tables": {"output_tables_as_markdown": True}}}
        def call():
            uploaded = self.client.files.create(file=str(path), purpose="parse")
            result = self.client.parsing.parse(
                file_id=uploaded.id, tier=tier, version="latest",
                output_options=options, expand=["markdown"], timeout=600,
            )
            pages = getattr(getattr(result, "markdown", None), "pages", None)
            if not pages:
                raise RuntimeError("LlamaParse returned no markdown pages")
            parts = []
            for page in pages:
                if not page.success or not isinstance(page.markdown, str):
                    raise RuntimeError("LlamaParse failed to parse a page")
                if page.markdown.strip():
                    parts.append(page.markdown.strip())
            if not parts:
                raise RuntimeError("LlamaParse returned empty content")
            return "\n\n".join(parts)
        return self.cache.get_or_run("parse", cache_material if cache_material is not None else path.read_bytes(),
                                     f"v2|latest|{tier}|{spreadsheet}|markdown_tables", call)
