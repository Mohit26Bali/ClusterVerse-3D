from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query, Request, Response

from app.api.deps import ServicesDep, SessionDep, ok
from app.schemas import experiments as schemas
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/experiments", tags=["experiments"])

ExperimentPath = Annotated[str, Path(pattern=r"^ex_[0-9a-f]{32}$")]


@router.post("", status_code=201, operation_id="saveExperiment")
def save(
    body: schemas.SaveExperimentRequest,
    request: Request,
    services: ServicesDep,
    session: SessionDep,
) -> ApiResponse[schemas.ExperimentSummary]:
    job = services.jobs.get(session, body.job_id)
    reduction = services.jobs.get(session, body.reduction_job_id) if body.reduction_job_id else None
    dataset_name = "deleted dataset"
    if job is not None:
        row = services.repository.dataset(session, job.task.request["dataset_id"])
        dataset_name = row.name if row else dataset_name
    saved = services.experiments.save(
        session, body.name, job, reduction, body.reduction_job_id is not None, dataset_name
    )
    return ok(request, saved)


@router.get("", operation_id="listExperiments")
def list_experiments(
    request: Request,
    services: ServicesDep,
    session: SessionDep,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    fingerprint: str | None = None,
) -> ApiResponse[schemas.ExperimentList]:
    return ok(request, services.experiments.listing(session, offset, limit, fingerprint))


@router.post("/compare", operation_id="compareExperiments")
def compare(
    body: schemas.CompareExperimentsRequest,
    request: Request,
    services: ServicesDep,
    session: SessionDep,
) -> ApiResponse[schemas.ExperimentComparison]:
    return ok(request, services.experiments.compare(session, body.experiment_ids))


@router.get("/{experiment_id}", operation_id="openExperiment")
def open_experiment(
    experiment_id: ExperimentPath, request: Request, services: ServicesDep, session: SessionDep
) -> ApiResponse[schemas.ExperimentDetail]:
    return ok(request, services.experiments.open(session, experiment_id))


@router.get("/{experiment_id}/export", operation_id="exportExperiment", response_class=Response)
def export(
    experiment_id: ExperimentPath,
    services: ServicesDep,
    session: SessionDep,
    format: Literal["json", "csv"] = "json",
) -> Response:
    if format == "csv":
        content, media = services.experiments.export_csv(session, experiment_id), "text/csv"
    else:
        record = services.experiments.record(session, experiment_id)
        content, media = record.model_dump_json(indent=2), "application/json"
    disposition = f'attachment; filename="{experiment_id}.{format}"'
    return Response(content, media_type=media, headers={"Content-Disposition": disposition})


@router.delete("/{experiment_id}", status_code=204, operation_id="deleteExperiment")
def delete(experiment_id: ExperimentPath, services: ServicesDep, session: SessionDep) -> Response:
    services.experiments.delete(session, experiment_id)
    return Response(status_code=204)
