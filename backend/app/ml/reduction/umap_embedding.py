"""UMAP (umap-learn). The library is imported on first use because loading it is slow."""

import time
import warnings
from typing import Literal

import numpy as np
from pydantic import Field

from app.core.config import Limits
from app.ml.common import (
    FloatArray,
    MLError,
    Notice,
    StrictModel,
    require_matrix,
    require_nonzero_rows,
    require_row_limit,
)
from app.ml.evaluation.metrics import Distance
from app.ml.reduction.base import ReductionResult

CAVEAT = (
    "UMAP preserves neighbourhood structure approximately. Distances between groups, densities "
    "and empty space are not guaranteed to reflect the original data."
)


class UMAPParams(StrictModel):
    n_components: Literal[2, 3] = 2
    n_neighbors: int = Field(default=15, ge=2)
    min_dist: float = Field(default=0.1, ge=0)
    spread: float = Field(default=1.0, gt=0)
    metric: Distance = "euclidean"
    random_state: int = Field(default=42, ge=0, le=2**32 - 1)


def run_umap(X: FloatArray, params: UMAPParams, limits: Limits) -> ReductionResult[None]:
    minimum = params.n_components + 3
    require_matrix(X, min_rows=minimum)
    require_row_limit(X, limits.max_rows_umap, "UMAP")
    n = X.shape[0]
    if params.n_neighbors >= n:
        raise MLError(
            "INVALID_PARAMETER", f"n_neighbors must be below the {n:,} usable rows.", "n_neighbors"
        )
    if params.min_dist > params.spread:
        raise MLError("INVALID_PARAMETER", "min_dist must not exceed spread.", "min_dist")
    if np.all(np.ptp(X, axis=0) == 0):
        raise MLError("ZERO_VARIANCE", "All rows are identical, so there is nothing to embed.")
    if params.metric == "cosine":
        require_nonzero_rows(X)

    import umap

    # Fixed choices: single thread (required for a seeded run) and the established layout
    # pipeline, so that a library default change cannot silently alter embeddings.
    reducer = umap.UMAP(**params.model_dump(), n_jobs=1, compatibility_layout=True, low_memory=True)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        started = time.perf_counter()
        embedding = np.asarray(reducer.fit_transform(X), dtype=np.float64)
        elapsed = (time.perf_counter() - started) * 1000

    notices = [
        Notice("UMAP_WARNING", str(item.message))
        for item in caught
        if issubclass(item.category, UserWarning)
    ]
    if not np.isfinite(embedding).all():
        raise MLError(
            "EMBEDDING_FAILED",
            "UMAP left some points without coordinates (a disconnected neighbour graph). "
            "Try a larger n_neighbors.",
            "n_neighbors",
        )
    return ReductionResult(
        method="umap",
        coordinates=embedding,
        params=params.model_dump() | {"compatibility_layout": True},
        caveat=CAVEAT,
        details=None,
        fit_ms=elapsed,
        warnings=notices,
    )
