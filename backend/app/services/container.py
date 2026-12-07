"""Wires the services together and owns their lifetime."""

import time
from dataclasses import dataclass

from app.core.config import Settings
from app.jobs.manager import JobManager
from app.services.datasets import DatasetService
from app.services.experiments import ExperimentService
from app.storage.database import Repository, SessionRow
from app.storage.files import FileStore


@dataclass
class Services:
    settings: Settings
    repository: Repository
    files: FileStore
    datasets: DatasetService
    experiments: ExperimentService
    jobs: JobManager

    def create_session(self, session_id: str) -> None:
        self.repository.add(SessionRow(id=session_id, created_at=time.time()))

    def delete_session(self, session_id: str) -> None:
        self.jobs.forget_session(session_id)
        self.datasets.evict([d.id for d in self.repository.datasets(session_id)])
        self.files.delete_session(session_id)
        self.repository.delete_session(session_id)

    def close(self) -> None:
        self.jobs.stop()
        self.repository.close()


def build_services(settings: Settings) -> Services:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    repository = Repository(settings.data_dir / "clusterverse.db")
    files = FileStore(settings.data_dir)
    return Services(
        settings=settings,
        repository=repository,
        files=files,
        datasets=DatasetService(settings, repository, files),
        experiments=ExperimentService(settings, repository, files),
        jobs=JobManager(
            workers=settings.workers,
            timeout_seconds=settings.job_timeout_seconds,
            max_active=settings.max_active_jobs_per_session,
            max_finished=settings.max_finished_jobs_per_session,
            warm=settings.warm_workers,
            max_finished_total=settings.max_finished_jobs_total,
            max_queued=settings.max_queued_jobs,
        ),
    )
