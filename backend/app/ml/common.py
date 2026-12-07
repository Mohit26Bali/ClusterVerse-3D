"""Types shared by the pure ML layer. Nothing here knows about HTTP or storage."""

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel, ConfigDict

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]

NOISE = -1


class MLError(Exception):
    """A problem with the data or parameters, described for the user."""

    def __init__(self, code: str, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field


@dataclass(frozen=True)
class Notice:
    """A warning that must reach the user."""

    code: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)


class StrictModel(BaseModel):
    """Configuration model: unknown fields and non-finite numbers are rejected."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


def require_matrix(X: FloatArray, min_rows: int = 1) -> None:
    if X.ndim != 2 or X.shape[1] < 1:
        raise MLError("INVALID_MATRIX", "The data must be a table with at least one feature.")
    if X.shape[0] < min_rows:
        raise MLError("TOO_FEW_ROWS", f"At least {min_rows} usable rows are required.")
    if not np.isfinite(X).all():
        raise MLError("NON_FINITE_VALUES", "The data contains missing or infinite values.")


def require_row_limit(X: FloatArray, limit: int, operation: str) -> None:
    if X.shape[0] > limit:
        raise MLError(
            "ROW_LIMIT_EXCEEDED",
            f"{operation} is limited to {limit:,} rows; this selection has {X.shape[0]:,}.",
        )


def require_nonzero_rows(X: FloatArray) -> None:
    zero = int((np.abs(X).max(axis=1) == 0).sum())
    if zero:
        raise MLError(
            "ZERO_VECTOR_COSINE",
            f"Cosine distance is undefined for all-zero rows; {zero} found after preprocessing. "
            "Choose another metric or preprocessing.",
            "metric",
        )
