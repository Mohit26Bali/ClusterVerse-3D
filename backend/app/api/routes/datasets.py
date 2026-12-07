"""Upload, inspect and delete datasets. Parsing is CPU work, so these run in the thread pool."""

from datetime import UTC, datetime
from typing import Annotated, Literal

import numpy as np
from fastapi import APIRouter, File, Form, Path, Query, Request, Response, UploadFile
from pydantic import ValidationError

from app.api.deps import ServicesDep, SessionDep, ok
from app.core.errors import AppError
from app.ml.ingestion.csv_reader import CsvOptions, ParsedDataset
from app.ml.ingestion.profile import correlation_matrix, profile_columns
from app.schemas import datasets as schemas
from app.schemas.common import ApiResponse, ErrorDetail
from app.services.container import Services
from app.services.samples import SAMPLES, sample_csv
from app.storage.database import DatasetRow

router = APIRouter(prefix="/datasets", tags=["datasets"])

DatasetPath = Annotated[str, Path(pattern=r"^ds_[0-9a-f]{32}$")]


def _summary(row: DatasetRow, services: Services) -> schemas.DatasetSummary:
    return schemas.DatasetSummary(
        id=row.id,
        name=row.name,
        size_bytes=row.size_bytes,
        n_rows=row.n_rows,
        n_columns=row.n_columns,
        fingerprint=row.fingerprint,
        is_sample=row.is_sample,
        created_at=datetime.fromtimestamp(row.created_at, UTC),
        expires_at=datetime.fromtimestamp(row.last_used_at + services.datasets.ttl_seconds, UTC),
    )


def _detail(row: DatasetRow, parsed: ParsedDataset, services: Services) -> schemas.DatasetDetail:
    return schemas.DatasetDetail(
        **_summary(row, services).model_dump(),
        columns=[schemas.ColumnOut.model_validate(c) for c in parsed.columns],
        encoding=parsed.encoding,
        delimiter=parsed.delimiter,
        decimal=parsed.decimal,
        duplicate_rows=parsed.duplicate_rows,
        sheet=parsed.sheet,
        sheets=list(parsed.sheets),
    )


@router.post("/upload", status_code=201, operation_id="uploadDataset")
def upload(
    request: Request,
    services: ServicesDep,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    options: Annotated[str, Form(description="CSV reading options as JSON")] = "{}",
) -> ApiResponse[schemas.DatasetDetail]:
    try:
        parsed_options = CsvOptions.model_validate_json(options)
    except ValidationError as exc:
        raise AppError(
            "VALIDATION_ERROR",
            "The reading options are not valid.",
            details=[
                ErrorDetail(field=".".join(["options", *map(str, e["loc"])]), message=e["msg"])
                for e in exc.errors()
            ],
        ) from exc
    # Reading one byte beyond the limit is enough for the parser to refuse the file.
    data = file.file.read(services.settings.limits.max_upload_bytes + 1)
    row, parsed = services.datasets.create(session, file.filename or "", data, parsed_options)
    return ok(request, _detail(row, parsed, services), parsed.warnings)


@router.get("", operation_id="listDatasets")
def list_datasets(
    request: Request, services: ServicesDep, session: SessionDep
) -> ApiResponse[schemas.DatasetList]:
    rows = services.repository.datasets(session)
    return ok(request, schemas.DatasetList(items=[_summary(r, services) for r in rows]))


@router.get("/samples", operation_id="listSamples")
def list_samples(request: Request, session: SessionDep) -> ApiResponse[schemas.SampleList]:
    items = [
        schemas.SampleOut(
            name=name,
            title=s.title,
            description=s.description,
            label_column=s.label_column,
        )
        for name, s in SAMPLES.items()
    ]
    return ok(request, schemas.SampleList(items=items))


@router.post("/samples/{name}", status_code=201, operation_id="createSample")
def create_sample(
    name: Literal["iris", "wine", "blobs", "moons"],
    request: Request,
    services: ServicesDep,
    session: SessionDep,
) -> ApiResponse[schemas.DatasetDetail]:
    row, parsed = services.datasets.create(
        session, f"sample-{name}.csv", sample_csv(name), CsvOptions(), is_sample=True
    )
    return ok(request, _detail(row, parsed, services), parsed.warnings)


@router.get("/{dataset_id}", operation_id="getDataset")
def get_dataset(
    dataset_id: DatasetPath, request: Request, services: ServicesDep, session: SessionDep
) -> ApiResponse[schemas.DatasetDetail]:
    row = services.datasets.get(session, dataset_id)
    parsed = services.datasets.load(row)
    return ok(request, _detail(row, parsed, services), parsed.warnings)


@router.get("/{dataset_id}/preview", operation_id="previewDataset")
def preview(
    dataset_id: DatasetPath,
    request: Request,
    services: ServicesDep,
    session: SessionDep,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ApiResponse[schemas.DatasetPreview]:
    parsed = services.datasets.load(services.datasets.get(session, dataset_id))
    window = parsed.frame.iloc[offset : offset + limit]

    def cell(value: object) -> float | str | None:
        if value is None:
            return None
        if isinstance(value, float | np.floating):
            if np.isnan(value):
                return None
            return float(value) if np.isfinite(value) else str(float(value))
        return str(value)

    rows = [[cell(v) for v in record] for record in window.itertuples(index=False, name=None)]
    # pandas may represent a missing text value as NaN.
    return ok(
        request,
        schemas.DatasetPreview(
            columns=[c.name for c in parsed.columns],
            rows=rows,
            offset=offset,
            total=len(parsed.frame),
        ),
    )


@router.get("/{dataset_id}/statistics", operation_id="datasetStatistics")
def statistics(
    dataset_id: DatasetPath,
    request: Request,
    services: ServicesDep,
    session: SessionDep,
    method: Literal["pearson", "spearman"] = "pearson",
) -> ApiResponse[schemas.DatasetStatistics]:
    parsed = services.datasets.load(services.datasets.get(session, dataset_id))
    return ok(
        request,
        schemas.DatasetStatistics(
            columns=[schemas.ColumnProfileOut.model_validate(p) for p in profile_columns(parsed)],
            correlation=schemas.CorrelationOut.model_validate(correlation_matrix(parsed, method)),
            duplicate_rows=parsed.duplicate_rows,
        ),
    )


@router.delete("/{dataset_id}", status_code=204, operation_id="deleteDataset")
def delete_dataset(dataset_id: DatasetPath, services: ServicesDep, session: SessionDep) -> Response:
    services.datasets.get(session, dataset_id)
    services.datasets.delete(session, dataset_id)
    return Response(status_code=204)
