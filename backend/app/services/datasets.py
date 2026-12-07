"""Session-scoped datasets: the original bytes are kept and parsed on demand."""

import re
import threading
import time
from collections import OrderedDict

from app.core.config import Settings
from app.core.errors import AppError
from app.ml.ingestion.csv_reader import CsvOptions, ParsedDataset, parse_csv
from app.ml.ingestion.excel_reader import parse_excel
from app.ml.ingestion.reader import parse_dataset
from app.storage.database import DatasetRow, Repository
from app.storage.files import FileStore, new_id

TEXT_EXTENSIONS = (".csv", ".tsv", ".txt")
ALLOWED_EXTENSIONS = (*TEXT_EXTENSIONS, ".xlsx")
CACHE_SIZE = 4
MAX_NAME = 120


def display_name(filename: str) -> str:
    """The client's filename is only ever a label, never part of a path."""
    base = re.split(r"[\\/]", filename)[-1]
    cleaned = "".join(c for c in base if c.isprintable()).strip()
    return cleaned[:MAX_NAME] or "dataset.csv"


def not_found() -> AppError:
    return AppError("NOT_FOUND", "That dataset does not exist or has expired.", 404)


class DatasetService:
    def __init__(self, settings: Settings, repository: Repository, files: FileStore) -> None:
        self.settings = settings
        self.repository = repository
        self.files = files
        self._cache: OrderedDict[str, ParsedDataset] = OrderedDict()
        self._lock = threading.Lock()

    @property
    def ttl_seconds(self) -> float:
        return self.settings.dataset_ttl_hours * 3600

    def create(
        self,
        session_id: str,
        filename: str,
        data: bytes,
        options: CsvOptions,
        *,
        is_sample: bool = False,
    ) -> tuple[DatasetRow, ParsedDataset]:
        name = display_name(filename)
        if not name.lower().endswith(ALLOWED_EXTENSIONS):
            raise AppError(
                "UNSUPPORTED_FILE_TYPE",
                f"Only {', '.join(ALLOWED_EXTENSIONS)} files are supported at present.",
                415,
            )
        if len(self.repository.datasets(session_id)) >= self.settings.max_datasets_per_session:
            raise AppError(
                "TOO_MANY_DATASETS",
                f"A session can hold {self.settings.max_datasets_per_session} datasets. "
                "Delete one first.",
                409,
            )
        # The extension states what the file claims to be; the content must agree.
        parser = parse_excel if name.lower().endswith(".xlsx") else parse_csv
        parsed = parser(data, options, self.settings.limits)
        now = time.time()
        row = DatasetRow(
            id=new_id("ds"),
            session_id=session_id,
            name=name,
            options=options.model_dump(mode="json"),
            size_bytes=len(data),
            n_rows=len(parsed.frame),
            n_columns=len(parsed.columns),
            fingerprint=f"sha256:{parsed.content_sha256}",
            is_sample=is_sample,
            created_at=now,
            last_used_at=now,
        )
        self.files.write_bytes(session_id, row.id, data)
        self.repository.add(row)
        self._remember(row.id, parsed)
        return row, parsed

    def get(self, session_id: str, dataset_id: str) -> DatasetRow:
        """Fetch a dataset and count it as used, which postpones its expiry."""
        row = self.repository.dataset(session_id, dataset_id)
        if row is None:
            raise not_found()
        if time.time() - row.last_used_at > self.ttl_seconds:
            self.delete(session_id, dataset_id)
            raise not_found()
        self.repository.dataset(session_id, dataset_id, used_at=time.time())
        return row

    def load(self, row: DatasetRow) -> ParsedDataset:
        with self._lock:
            if cached := self._cache.get(row.id):
                self._cache.move_to_end(row.id)
                return cached
        path = self.files.path(row.session_id, row.id)
        if not path.exists():
            raise not_found()
        parsed = parse_dataset(
            path.read_bytes(), CsvOptions.model_validate(row.options), self.settings.limits
        )
        self._remember(row.id, parsed)
        return parsed

    def delete(self, session_id: str, dataset_id: str) -> None:
        self.files.delete(session_id, dataset_id)
        self.repository.delete_dataset(session_id, dataset_id)
        self.evict([dataset_id])

    def evict(self, dataset_ids: list[str]) -> None:
        with self._lock:
            for dataset_id in dataset_ids:
                self._cache.pop(dataset_id, None)

    def sweep(self, now: float | None = None) -> int:
        """Delete raw data that has not been used within the retention period."""
        idle = self.repository.idle_datasets((now or time.time()) - self.ttl_seconds)
        for row in idle:
            self.delete(row.session_id, row.id)
        return len(idle)

    def _remember(self, dataset_id: str, parsed: ParsedDataset) -> None:
        with self._lock:
            self._cache[dataset_id] = parsed
            self._cache.move_to_end(dataset_id)
            while len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
