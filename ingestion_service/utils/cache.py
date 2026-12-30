import hashlib
import json
from pathlib import Path
import tempfile
from threading import Lock


class ResponseCache:
    """Cache successful responses; concurrent identical calls share one result."""
    def __init__(self, directory: Path):
        self.directory = directory
        # A bounded lock table avoids accumulating one lock for every cached item.
        self._locks = [Lock() for _ in range(64)]

    def get_or_run(self, namespace, content: bytes, configuration, call):
        key = hashlib.sha256(content + b"\0" + configuration.encode()).hexdigest()
        path = self.directory / namespace / f"{key}.json"
        lock = self._locks[int(key[:8], 16) % len(self._locks)]

        with lock:
            if path.is_file():
                return json.loads(path.read_text(encoding="utf-8"))

            value = call()
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=path.parent, delete=False
                ) as handle:
                    temporary = Path(handle.name)
                    json.dump(value, handle, ensure_ascii=False)
                temporary.replace(path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            return value
