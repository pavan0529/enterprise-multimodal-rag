from hashlib import sha256
from pathlib import Path
from ingestion_service.models.document import SourceFile

SUPPORTED = {".pdf", ".docx", ".pptx", ".xlsx"}


def describe(path: Path, root: Path, max_file_mb: int, profile: str = ""):
    path = path.resolve()
    logical = path.relative_to(root.resolve()).as_posix()
    if path.suffix.lower() not in SUPPORTED:
        raise ValueError("Unsupported format; use PDF, DOCX, PPTX or XLSX")
    if path.stat().st_size > max_file_mb * 1024 * 1024:
        raise ValueError("File exceeds configured size limit")
    digest = sha256(path.read_bytes()).hexdigest()
    file_id = sha256(f"{logical}\0{digest}\0{profile}".encode()).hexdigest()
    return SourceFile(path, logical, file_id, digest, path.suffix.lower()[1:])


def discover(root: Path):
    if not root.is_dir():
        raise FileNotFoundError(f"Document directory not found: {root}")
    return sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink()
                  and not p.name.startswith("~$") and p.suffix.lower() in SUPPORTED)


def base_metadata(source):
    return {"file_id": source.file_id, "file_name": source.path.name,
            "source_path": source.logical_name, "file_type": source.file_type,
            "checksum": source.checksum}
