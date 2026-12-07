"""Files on disk, addressed only by server-generated identifiers."""

import gzip
import json
import re
import secrets
import shutil
from pathlib import Path
from typing import Any

SESSION_ID = re.compile(r"[0-9a-f]{64}")
RESOURCE_ID = re.compile(r"(ds|ex|job)_[0-9a-f]{32}")


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(16)}"


class FileStore:
    def __init__(self, root: Path) -> None:
        self.root = root / "sessions"

    def _session_dir(self, session_id: str) -> Path:
        if not SESSION_ID.fullmatch(session_id):
            raise ValueError("invalid session id")
        return self.root / session_id

    def path(self, session_id: str, resource_id: str) -> Path:
        if not RESOURCE_ID.fullmatch(resource_id):
            raise ValueError("invalid resource id")
        suffix = ".csv" if resource_id.startswith("ds_") else ".json.gz"
        return self._session_dir(session_id) / f"{resource_id}{suffix}"

    def write_bytes(self, session_id: str, resource_id: str, data: bytes) -> None:
        target = self.path(session_id, resource_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        partial.write_bytes(data)
        partial.replace(target)

    def write_json(self, session_id: str, resource_id: str, value: Any) -> None:
        encoded = json.dumps(value, allow_nan=False, separators=(",", ":")).encode()
        self.write_bytes(session_id, resource_id, gzip.compress(encoded, compresslevel=5))

    def read_json(self, session_id: str, resource_id: str) -> Any:
        return json.loads(gzip.decompress(self.path(session_id, resource_id).read_bytes()))

    def delete(self, session_id: str, resource_id: str) -> None:
        self.path(session_id, resource_id).unlink(missing_ok=True)

    def delete_session(self, session_id: str) -> None:
        shutil.rmtree(self._session_dir(session_id), ignore_errors=True)
