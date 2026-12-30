from dataclasses import dataclass, field
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[2]


def _env(name, default=""):
    return os.getenv(name, default).strip()


def _num(name, default, low, high):
    value = int(_env(name, str(default)))
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


@dataclass(frozen=True)
class Settings:
    mongo_uri: str = field(repr=False)
    anthropic_key: str = field(repr=False)
    llama_key: str = field(repr=False)
    database: str
    vector_collection: str
    manifest_collection: str
    vector_index: str
    claude_model: str
    visual_tier: str
    excel_tier: str
    embedding_model: str
    screenshot_base_url: str
    data_dir: Path
    dpi: int = 150
    max_file_mb: int = 20
    max_pdf_pages: int = 60
    max_excel_rows: int = 1000
    max_excel_columns: int = 80
    excel_batch_rows: int = 50
    chunk_size: int = 384
    chunk_overlap: int = 48
    embedding_dimensions: int = 384
    ingestion_max_workers: int = 2
    conversation_collection: str = "conversations"
    chat_top_k: int = 4
    chat_history_turns: int = 10
    chat_memory_tokens: int = 2000

    @classmethod
    def load(cls):
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env", override=False)
        base = Path(_env("DATA_DIR", "data"))
        if not base.is_absolute():
            base = ROOT / base
        visual = _env("LLAMAPARSE_VISUAL_TIER", "cost_effective")
        excel = _env("LLAMAPARSE_EXCEL_TIER", "cost_effective")
        tiers = {"fast", "cost_effective", "agentic", "agentic_plus"}
        if visual not in tiers or excel not in tiers:
            raise ValueError("Invalid parsing tier")
        chunk = _num("CHUNK_SIZE", 384, 128, 448)
        overlap = _num("CHUNK_OVERLAP", 48, 0, 100)
        if overlap >= chunk:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
        model = _env("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
        if model != "BAAI/bge-small-en-v1.5":
            raise ValueError("The vector index is fixed to BGE-small-en-v1.5 (384 dimensions)")
        vector_collection = _env("MONGODB_VECTOR_COLLECTION", "knowledge_vectors")
        manifest_collection = _env("MONGODB_MANIFEST_COLLECTION", "ingestion_manifest")
        conversation_collection = _env("MONGODB_CONVERSATION_COLLECTION", "conversations")
        if len({vector_collection, manifest_collection, conversation_collection}) != 3:
            raise ValueError("Vector, manifest and conversation collections must be distinct")
        return cls(
            mongo_uri=_env("MONGODB_URI"),
            anthropic_key=_env("ANTHROPIC_API_KEY"),
            llama_key=_env("LLAMA_CLOUD_API_KEY"),
            database=_env("MONGODB_DATABASE", "enterprise_rag"),
            vector_collection=vector_collection,
            manifest_collection=manifest_collection,
            vector_index=_env("MONGODB_VECTOR_INDEX", "knowledge_vector_index"),
            claude_model=_env("CLAUDE_MODEL", "claude-haiku-5-5"),
            visual_tier=visual, excel_tier=excel, embedding_model=model,
            screenshot_base_url=_env("SCREENSHOT_BASE_URL", "http://localhost:8000/screenshots").rstrip("/"),
            data_dir=base,
            dpi=_num("SCREENSHOT_DPI", 150, 72, 220),
            max_file_mb=_num("MAX_FILE_MB", 20, 1, 50),
            max_pdf_pages=_num("MAX_PDF_PAGES", 60, 1, 200),
            max_excel_rows=_num("MAX_EXCEL_ROWS", 1000, 1, 10000),
            max_excel_columns=_num("MAX_EXCEL_COLUMNS", 80, 1, 200),
            excel_batch_rows=_num("EXCEL_BATCH_ROWS", 50, 1, 100),
            chunk_size=chunk, chunk_overlap=overlap,
            ingestion_max_workers=_num("INGESTION_MAX_WORKERS", 2, 1, 4),
            conversation_collection=conversation_collection,
            chat_top_k=_num("CHAT_TOP_K", 4, 1, 6),
            chat_history_turns=_num("CHAT_HISTORY_TURNS", 10, 1, 20),
            chat_memory_tokens=_num("CHAT_MEMORY_TOKENS", 2000, 256, 6000),
        )

    def require(self, *names):
        missing = [name for name in names if not getattr(self, name)]
        if missing:
            raise ValueError("Missing configuration: " + ", ".join(missing) + ". Set values in .env.")
