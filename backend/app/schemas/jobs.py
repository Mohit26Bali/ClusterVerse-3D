from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.results import AgreementOut, JobResult

JobState = Literal["queued", "running", "succeeded", "failed", "cancelled", "timed_out"]


class JobAccepted(BaseModel):
    job_id: str
    state: JobState


class JobErrorOut(BaseModel):
    code: str
    message: str
    field: str | None


class AgreementRequest(BaseModel):
    first: str = Field(pattern=r"^job_[0-9a-f]{32}$")
    second: str = Field(pattern=r"^job_[0-9a-f]{32}$")


class RunAgreement(BaseModel):
    agreement: AgreementOut
    """Over rows both runs analysed and neither marked as noise."""
    same_rows: bool


class JobOut(BaseModel):
    id: str
    kind: str
    state: JobState
    stage: str
    """The step currently running; there are no invented percentages."""
    workers_ready: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    elapsed_ms: float | None
    error: JobErrorOut | None
    result: JobResult | None
