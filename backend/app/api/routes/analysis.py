"""Preprocessing preview and every computation. Fits always run as jobs in worker processes."""

from datetime import UTC, datetime
from typing import Annotated

import numpy as np
from fastapi import APIRouter, Path, Request

from app.api.deps import ServicesDep, SessionDep, ok
from app.core.errors import AppError
from app.jobs.manager import Job, TooManyJobs
from app.ml.evaluation.agreement import agreement
from app.ml.ingestion.profile import summarise_numeric
from app.ml.preprocessing.pipeline import preprocess
from app.schemas import analysis, datasets, jobs
from app.schemas.common import ApiResponse
from app.schemas.results import AgreementOut, PreprocessingReportOut
from app.services.computations import Task
from app.services.container import Services

router = APIRouter(tags=["analysis"])

JobPath = Annotated[str, Path(pattern=r"^job_[0-9a-f]{32}$")]
HEAD_ROWS = 20


@router.post("/preprocessing/preview", operation_id="previewPreprocessing")
def preview_preprocessing(
    body: analysis.PreprocessingPreviewRequest,
    request: Request,
    services: ServicesDep,
    session: SessionDep,
) -> ApiResponse[datasets.PreprocessingPreview]:
    """Show what a configuration would do. Sampling does not apply to the preview."""
    parsed = services.datasets.load(services.datasets.get(session, body.dataset_id))
    data = preprocess(parsed, body.preprocessing)
    summaries = [
        datasets.FeaturePreview(
            feature=name,
            before=datasets.NumericSummaryOut.model_validate(
                summarise_numeric(parsed.frame[name].to_numpy(dtype="float64"))
            ),
            after=datasets.NumericSummaryOut.model_validate(summarise_numeric(data.X[:, j])),
            center=float(data.center[j]),
            scale=float(data.scale[j]),
        )
        for j, name in enumerate(data.features)
    ]
    return ok(
        request,
        datasets.PreprocessingPreview(
            features=data.features,
            report=PreprocessingReportOut.model_validate(data.report),
            summaries=summaries,
            head=data.X[:HEAD_ROWS].tolist(),
            head_row_indices=data.row_indices[:HEAD_ROWS].tolist(),
        ),
        data.warnings,
    )


def _submit(
    kind: str,
    body: analysis.DataRequest,
    request: Request,
    services: Services,
    session: str,
) -> ApiResponse[jobs.JobAccepted]:
    row = services.datasets.get(session, body.dataset_id)
    task = Task(
        kind=kind,
        request=body.model_dump(mode="json"),
        data_path=str(services.files.path(session, row.id)),
        csv_options=row.options,
        limits=services.settings.limits.model_dump(),
    )
    try:
        job = services.jobs.submit(session, task)
    except TooManyJobs as exc:
        raise AppError(
            "TOO_MANY_JOBS", "Wait for a running job to finish, or cancel one.", 429
        ) from exc
    return ok(request, jobs.JobAccepted(job_id=job.id, state=job.state))


def _job_route(path: str, kind: str, model: type[analysis.DataRequest], operation: str) -> None:
    def endpoint(
        body: analysis.DataRequest, request: Request, services: ServicesDep, session: SessionDep
    ) -> ApiResponse[jobs.JobAccepted]:
        return _submit(kind, body, request, services, session)

    # FastAPI reads the annotation to validate and document the body.
    endpoint.__annotations__["body"] = model
    router.add_api_route(path, endpoint, methods=["POST"], status_code=202, operation_id=operation)


_job_route("/clustering/run", "cluster_run", analysis.ClusterRequest, "runClustering")
_job_route("/clustering/compare", "comparison", analysis.CompareRequest, "compareClustering")
_job_route("/clustering/k-selection", "k_selection", analysis.KSelectionRequest, "exploreK")
_job_route("/clustering/k-distance", "k_distance", analysis.KDistanceRequest, "kDistance")
_job_route("/visualization/reduce", "reduction", analysis.ReduceRequest, "reduce")
_job_route("/visualization/points", "points", analysis.PointsRequest, "plotPoints")
_job_route("/simulations/kmeans", "kmeans_trace", analysis.KMeansTraceRequest, "traceKMeans")
_job_route("/simulations/dbscan", "dbscan_trace", analysis.DBSCANTraceRequest, "traceDBSCAN")
_job_route(
    "/simulations/hierarchical",
    "hierarchical_trace",
    analysis.HierarchicalTraceRequest,
    "traceHierarchical",
)


def _describe(job: Job, services: Services) -> jobs.JobOut:
    def moment(value: float | None) -> datetime | None:
        return None if value is None else datetime.fromtimestamp(value, UTC)

    elapsed = None
    if job.started_at is not None:
        end = job.finished_at or datetime.now(UTC).timestamp()
        elapsed = (end - job.started_at) * 1000
    stage = job.stage
    if job.state == "queued" and services.jobs.ready_workers == 0:
        stage = "starting computation processes"
    return jobs.JobOut.model_validate(
        {
            "id": job.id,
            "kind": job.task.kind,
            "state": job.state,
            "stage": stage,
            "workers_ready": services.jobs.ready_workers,
            "created_at": moment(job.created_at),
            "started_at": moment(job.started_at),
            "finished_at": moment(job.finished_at),
            "elapsed_ms": elapsed,
            "error": None
            if job.error is None
            else {"code": job.error.code, "message": job.error.message, "field": job.error.field},
            "result": job.result,
        }
    )


def _found(job: Job | None) -> Job:
    if job is None:
        raise AppError("NOT_FOUND", "That job does not exist or has expired.", 404)
    return job


@router.post("/jobs/agreement", operation_id="runAgreement")
def run_agreement(
    body: jobs.AgreementRequest, request: Request, services: ServicesDep, session: SessionDep
) -> ApiResponse[jobs.RunAgreement]:
    """How similarly two finished runs on the same file partitioned their shared rows."""
    results = []
    for job_id in (body.first, body.second):
        job = _found(services.jobs.get(session, job_id))
        if job.state != "succeeded" or job.result is None or job.task.kind != "cluster_run":
            raise AppError("JOB_NOT_FINISHED", "Both must be finished clustering runs.", 409)
        results.append(job.result)
    first, second = results
    if first["context"]["fingerprint"] != second["context"]["fingerprint"]:
        raise AppError("DIFFERENT_DATA", "The two runs used different files.")
    rows_a = np.asarray(first["context"]["row_indices"])
    rows_b = np.asarray(second["context"]["row_indices"])
    _, in_a, in_b = np.intersect1d(rows_a, rows_b, assume_unique=True, return_indices=True)
    shared = agreement(
        np.asarray(first["run"]["labels"])[in_a], np.asarray(second["run"]["labels"])[in_b]
    )
    return ok(
        request,
        jobs.RunAgreement(
            agreement=AgreementOut.model_validate(shared),
            same_rows=bool(np.array_equal(rows_a, rows_b)),
        ),
    )


@router.get("/jobs/{job_id}", operation_id="getJob")
def get_job(
    job_id: JobPath, request: Request, services: ServicesDep, session: SessionDep
) -> ApiResponse[jobs.JobOut]:
    job = _found(services.jobs.get(session, job_id))
    return ok(request, _describe(job, services))


@router.delete("/jobs/{job_id}", operation_id="cancelJob")
def cancel_job(
    job_id: JobPath,
    request: Request,
    services: ServicesDep,
    session: SessionDep,
) -> ApiResponse[jobs.JobOut]:
    job = _found(services.jobs.cancel(session, job_id))
    return ok(request, _describe(job, services))
