"""Saving, reopening, comparing and exporting experiments. No raw feature values are stored."""

import csv
import io
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import numpy as np

from app.core.config import Settings
from app.core.errors import AppError
from app.jobs.manager import Job
from app.ml.evaluation.agreement import agreement
from app.schemas import experiments as schemas
from app.schemas.results import (
    AgreementOut,
    ComparisonResult,
    DataContext,
    PairOut,
    ReductionOut,
    RunOut,
)
from app.storage.database import ExperimentRow, Repository
from app.storage.files import FileStore, new_id

SAVABLE = ("cluster_run", "comparison")
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: Any) -> Any:
    """Stop spreadsheet programs from executing text as a formula. Numbers are untouched."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


COMPARABILITY: dict[str, Callable[[DataContext], object]] = {
    "dataset": lambda c: c.fingerprint,
    "features": lambda c: sorted(c.features),
    "preprocessing": lambda c: c.preprocessing_report,
    "rows": lambda c: c.row_indices,
    "clustering space": lambda c: (c.space, c.reduction),
}


def not_found() -> AppError:
    return AppError("NOT_FOUND", "That experiment does not exist.", 404)


def _runs(result: dict[str, Any]) -> list[dict[str, Any]]:
    return [result["run"]] if result["kind"] == "cluster_run" else result["runs"]


def _summary(run: dict[str, Any]) -> dict[str, Any]:
    return schemas.RunSummary(
        algorithm=run["algorithm"]["name"],
        params=run["algorithm"]["params"],
        n_clusters=run["summary"]["n_clusters"],
        noise_percent=run["summary"]["noise_percent"],
        silhouette=run["evaluation"]["silhouette"]["value"],
        fit_ms=run["fit_ms"],
    ).model_dump(mode="json")


def _finished(job: Job | None, kinds: tuple[str, ...]) -> Job:
    if job is None:
        raise AppError("NOT_FOUND", "That job does not exist or has expired.", 404)
    if job.state != "succeeded" or job.result is None:
        raise AppError("JOB_NOT_FINISHED", "Only a successfully finished job can be saved.", 409)
    if job.task.kind not in kinds:
        raise AppError("WRONG_JOB_KIND", f"Expected a job of kind: {', '.join(kinds)}.", 422)
    return job


class ExperimentService:
    def __init__(self, settings: Settings, repository: Repository, files: FileStore) -> None:
        self.settings = settings
        self.repository = repository
        self.files = files

    def save(
        self,
        session_id: str,
        name: str,
        job: Job | None,
        reduction: Job | None,
        reduction_requested: bool,
        dataset_name: str,
    ) -> schemas.ExperimentSummary:
        job = _finished(job, SAVABLE)
        assert job.result is not None
        embedding = None
        if reduction_requested:
            reduction = _finished(reduction, ("reduction",))
            assert reduction.result is not None
            context, other = job.result["context"], reduction.result["context"]
            if any(context[k] != other[k] for k in ("fingerprint", "features", "row_indices")):
                raise AppError(
                    "PROJECTION_MISMATCH",
                    "The projection covers different data, features or rows than the experiment.",
                )
            embedding = reduction.result
        _, total = self.repository.experiments(session_id, limit=1)
        if total >= self.settings.max_experiments_per_session:
            raise AppError("TOO_MANY_EXPERIMENTS", "Delete some saved experiments first.", 409)

        experiment_id, now = new_id("ex"), time.time()
        record = {
            "id": experiment_id,
            "name": name,
            "kind": job.task.kind,
            "created_at": datetime.fromtimestamp(now, UTC).isoformat(),
            "dataset_name": dataset_name,
            "request": job.task.request,
            "result": job.result,
            "embedding": embedding,
        }
        self.files.write_json(session_id, experiment_id, record)
        row = ExperimentRow(
            id=experiment_id,
            session_id=session_id,
            name=name,
            kind=job.task.kind,
            dataset_name=dataset_name,
            fingerprint=job.result["context"]["fingerprint"],
            summary=[_summary(run) for run in _runs(job.result)],
            created_at=now,
        )
        self.repository.add(row)
        return self._describe(row)

    def listing(
        self, session_id: str, offset: int, limit: int, fingerprint: str | None
    ) -> schemas.ExperimentList:
        rows, total = self.repository.experiments(session_id, offset, limit, fingerprint)
        return schemas.ExperimentList(
            items=[self._describe(r) for r in rows], total=total, offset=offset, limit=limit
        )

    def open(self, session_id: str, experiment_id: str) -> schemas.ExperimentDetail:
        record = self._record(session_id, experiment_id)
        context = record.result.context
        same = [
            d for d in self.repository.datasets(session_id) if d.fingerprint == context.fingerprint
        ]
        preferred = next((d for d in same if d.id == context.dataset_id), None)
        match = preferred or (same[0] if same else None)
        return schemas.ExperimentDetail(experiment=record, dataset_id=match.id if match else None)

    def delete(self, session_id: str, experiment_id: str) -> None:
        if self.repository.experiment(session_id, experiment_id) is None:
            raise not_found()
        self.files.delete(session_id, experiment_id)
        self.repository.delete_experiment(session_id, experiment_id)

    def compare(self, session_id: str, ids: list[str]) -> schemas.ExperimentComparison:
        records = [self._record(session_id, i) for i in dict.fromkeys(ids)]
        if len(records) < 2:
            raise AppError("INVALID_PARAMETER", "Choose at least two different experiments.")
        runs: list[schemas.ComparedRun] = []
        sources: list[tuple[str, np.ndarray, np.ndarray]] = []
        for record in records:
            result = record.result
            run_list: list[RunOut] = (
                result.runs if isinstance(result, ComparisonResult) else [result.run]
            )
            for run in run_list:
                runs.append(
                    schemas.ComparedRun(
                        experiment_id=record.id,
                        experiment_name=record.name,
                        run=schemas.RunSummary.model_validate(
                            _summary(run.model_dump(mode="json"))
                        ),
                        evaluation=run.evaluation,
                    )
                )
                sources.append(
                    (
                        result.context.fingerprint,
                        np.asarray(result.context.row_indices),
                        np.asarray(run.labels),
                    )
                )

        first = records[0].result.context
        differences = []
        scalers = {r.request["preprocessing"]["scaler"] for r in records}
        for aspect, read in COMPARABILITY.items():
            if any(read(r.result.context) != read(first) for r in records[1:]):
                differences.append(f"Different {aspect}.")
        if len(scalers) > 1 and "Different preprocessing." not in differences:
            differences.append("Different preprocessing.")

        agreements = []
        for i in range(len(sources)):
            for j in range(i + 1, len(sources)):
                (data_a, rows_a, labels_a), (data_b, rows_b, labels_b) = sources[i], sources[j]
                if data_a != data_b:
                    continue
                _, in_a, in_b = np.intersect1d(
                    rows_a, rows_b, assume_unique=True, return_indices=True
                )
                shared = agreement(labels_a[in_a], labels_b[in_b])
                agreements.append(
                    PairOut(first=i, second=j, agreement=AgreementOut.model_validate(shared))
                )
        return schemas.ExperimentComparison(
            runs=runs, comparable=not differences, differences=differences, agreements=agreements
        )

    def export_csv(self, session_id: str, experiment_id: str) -> str:
        """One line per analysed row: its position in the upload, cluster ids and coordinates."""
        record = self._record(session_id, experiment_id)
        result = record.result
        runs = result.runs if isinstance(result, ComparisonResult) else [result.run]
        header = ["row_index"]
        columns: list[list[Any]] = [list(result.context.row_indices)]
        for index, run in enumerate(runs):
            name = run.algorithm.name if len(runs) == 1 else f"{run.algorithm.name}_{index + 1}"
            header.append(f"{name}_cluster")
            columns.append(list(run.labels))
        embedding: ReductionOut | None = record.embedding
        if embedding is not None:
            for axis in range(len(embedding.coordinates[0])):
                header.append(f"{embedding.method}_{axis + 1}")
                columns.append([row[axis] for row in embedding.coordinates])
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow([safe_cell(h) for h in header])
        for line in zip(*columns, strict=True):
            writer.writerow([safe_cell(v) for v in line])
        return buffer.getvalue()

    def record(self, session_id: str, experiment_id: str) -> schemas.ExperimentRecord:
        return self._record(session_id, experiment_id)

    def _record(self, session_id: str, experiment_id: str) -> schemas.ExperimentRecord:
        if self.repository.experiment(session_id, experiment_id) is None:
            raise not_found()
        return schemas.ExperimentRecord.model_validate(
            self.files.read_json(session_id, experiment_id)
        )

    @staticmethod
    def _describe(row: ExperimentRow) -> schemas.ExperimentSummary:
        return schemas.ExperimentSummary.model_validate(
            {
                "id": row.id,
                "name": row.name,
                "kind": row.kind,
                "created_at": datetime.fromtimestamp(row.created_at, UTC),
                "dataset_name": row.dataset_name,
                "fingerprint": row.fingerprint,
                "runs": row.summary,
            }
        )
