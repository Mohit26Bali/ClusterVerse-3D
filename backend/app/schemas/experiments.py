"""Saved experiments. Results are always taken from a server-side job, never from the client."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.schemas.results import (
    ClusterRunResult,
    ComparisonResult,
    EvaluationOut,
    PairOut,
    ReductionOut,
)

ExperimentId = Annotated[str, Field(pattern=r"^ex_[0-9a-f]{32}$")]
JobId = Annotated[str, Field(pattern=r"^job_[0-9a-f]{32}$")]
SavedResult = Annotated[ClusterRunResult | ComparisonResult, Field(discriminator="kind")]


class SaveExperimentRequest(BaseModel):
    job_id: JobId
    name: str = Field(min_length=1, max_length=120)
    reduction_job_id: JobId | None = None
    """A finished projection of the same data, to keep with the experiment."""


class CompareExperimentsRequest(BaseModel):
    experiment_ids: list[ExperimentId] = Field(min_length=2, max_length=6)


class RunSummary(BaseModel):
    algorithm: str
    params: dict[str, Any]
    n_clusters: int
    noise_percent: float
    silhouette: float | None
    fit_ms: float


class ExperimentSummary(BaseModel):
    id: str
    name: str
    kind: Literal["cluster_run", "comparison"]
    created_at: datetime
    dataset_name: str
    fingerprint: str
    runs: list[RunSummary]


class ExperimentList(BaseModel):
    items: list[ExperimentSummary]
    total: int
    offset: int
    limit: int


class ExperimentRecord(BaseModel):
    id: str
    name: str
    kind: Literal["cluster_run", "comparison"]
    created_at: datetime
    dataset_name: str
    request: dict[str, Any]
    result: SavedResult
    embedding: ReductionOut | None


class ExperimentDetail(BaseModel):
    experiment: ExperimentRecord
    dataset_id: str | None
    """A dataset currently in this session with the same fingerprint, for reruns."""


class ComparedRun(BaseModel):
    experiment_id: str
    experiment_name: str
    run: RunSummary
    evaluation: EvaluationOut


class ExperimentComparison(BaseModel):
    runs: list[ComparedRun]
    comparable: bool
    differences: list[str]
    """Why metric values should not be compared directly."""
    agreements: list[PairOut]
    """Between runs on the same dataset, over shared rows. Indices refer to `runs`."""
