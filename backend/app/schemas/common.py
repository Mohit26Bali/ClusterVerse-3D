"""Response envelopes shared by every endpoint (docs/03-api-contract.md)."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ApiWarning(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class Meta(BaseModel):
    request_id: str
    versions: dict[str, str]


class ApiResponse[DataT](BaseModel):
    data: DataT
    warnings: list[ApiWarning]
    meta: Meta


class ErrorDetail(BaseModel):
    field: str | None = None
    message: str | None = None


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: ErrorBody
    request_id: str
