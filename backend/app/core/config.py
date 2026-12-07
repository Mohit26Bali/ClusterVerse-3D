"""Application settings. Every value can be overridden with a CLUSTERVERSE_ variable."""

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


class Limits(BaseModel):
    """Approved starting limits (docs/01-architecture.md, section 6)."""

    max_upload_bytes: PositiveInt = 25 * 1024 * 1024
    max_excel_unpacked_bytes: PositiveInt = 150 * 1024 * 1024
    max_excel_cells: PositiveInt = 500_000
    """Workbooks read about ten times slower than CSV: this keeps a read near half a minute."""
    max_rows: PositiveInt = 100_000
    max_columns: PositiveInt = 200
    max_rows_kmeans: PositiveInt = 100_000
    max_rows_dbscan: PositiveInt = 50_000
    max_neighbor_pairs: PositiveInt = 50_000_000
    max_rows_hierarchical: PositiveInt = 10_000
    max_rows_tsne: PositiveInt = 10_000
    max_rows_umap: PositiveInt = 50_000
    max_rows_exact_silhouette: PositiveInt = 10_000
    max_points_3d: PositiveInt = 20_000
    max_rows_kmeans_simulator: PositiveInt = 2_000
    max_rows_hierarchical_simulator: PositiveInt = 60
    max_rows_dbscan_simulator: PositiveInt = 1_000


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CLUSTERVERSE_",
        env_nested_delimiter="__",
        env_file=BACKEND_DIR / ".env",
        extra="ignore",
    )

    log_level: str = "INFO"
    data_dir: Path = PROJECT_DIR / "data"
    dataset_ttl_hours: PositiveInt = 24
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]
    allowed_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]
    """Browser origins allowed to change data."""
    cookie_secure: bool = False
    """Set to true when served over HTTPS."""
    workers: PositiveInt = 2
    warm_workers: bool = True
    """Compile UMAP when a worker starts, so the first projection is not slow."""
    job_timeout_seconds: PositiveInt = 600
    max_active_jobs_per_session: PositiveInt = 4
    max_finished_jobs_per_session: PositiveInt = 20
    """Kept separately for results and for supporting computations such as plot coordinates."""
    max_finished_jobs_total: PositiveInt = 200
    """Across all sessions, so that results held in memory stay bounded."""
    max_queued_jobs: PositiveInt = 40
    max_datasets_per_session: PositiveInt = 20
    max_experiments_per_session: PositiveInt = 500
    limits: Limits = Limits()


@lru_cache
def get_settings() -> Settings:
    return Settings()
