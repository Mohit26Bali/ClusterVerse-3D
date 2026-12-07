"""t-SNE (scikit-learn, Barnes-Hut)."""

import time
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import Field
from sklearn.manifold import TSNE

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
from app.ml.reduction.base import ReductionResult, require_dimensions

CAVEAT = (
    "t-SNE shows local neighbourhoods. Distances between groups, group sizes and gaps are not "
    "reliable, and new points cannot be added to this map."
)


# scikit-learn spends the first 250 iterations on early exaggeration. With no iterations after
# that it reports a meaningless KL divergence, so refinement is required.
MIN_ITERATIONS = 500


class TSNEParams(StrictModel):
    n_components: Literal[2, 3] = 2
    perplexity: float = Field(default=30.0, gt=0)
    learning_rate: float | Literal["auto"] = "auto"
    max_iter: int = Field(default=1000, ge=MIN_ITERATIONS, le=5000)
    init: Literal["pca", "random"] = "pca"
    metric: Distance = "euclidean"
    random_state: int = Field(default=42, ge=0, le=2**32 - 1)


@dataclass(frozen=True)
class TSNEDetails:
    kl_divergence: float | None
    """Not comparable across different perplexities."""
    iterations: int
    learning_rate: float


def run_tsne(X: FloatArray, params: TSNEParams, limits: Limits) -> ReductionResult[TSNEDetails]:
    require_matrix(X, min_rows=2)
    require_row_limit(X, limits.max_rows_tsne, "t-SNE")
    n = X.shape[0]
    if params.perplexity >= n:
        raise MLError(
            "INVALID_PARAMETER", f"Perplexity must be below the {n:,} usable rows.", "perplexity"
        )
    if isinstance(params.learning_rate, float) and params.learning_rate <= 0:
        raise MLError("INVALID_PARAMETER", "The learning rate must be positive.", "learning_rate")
    if params.init == "pca":
        require_dimensions(params.n_components, X.shape[1])
    if np.all(np.ptp(X, axis=0) == 0):
        raise MLError("ZERO_VARIANCE", "All rows are identical, so there is nothing to embed.")
    if params.metric == "cosine":
        require_nonzero_rows(X)
    notices = []
    if 3 * params.perplexity >= n - 1:
        notices.append(
            Notice(
                "HIGH_PERPLEXITY",
                "Perplexity is large for this many rows; neighbourhoods cover most of the data.",
            )
        )

    estimator = TSNE(
        n_components=params.n_components,
        perplexity=params.perplexity,
        learning_rate=params.learning_rate,
        max_iter=params.max_iter,
        init=params.init,
        metric=params.metric,
        method="barnes_hut",
        random_state=params.random_state,
        n_jobs=1,
    )
    started = time.perf_counter()
    embedding = estimator.fit_transform(X)
    elapsed = (time.perf_counter() - started) * 1000
    divergence: float | None = float(estimator.kl_divergence_)
    if divergence is not None and not 0 <= divergence < np.finfo(float).max:
        divergence = None
        notices.append(
            Notice("KL_UNAVAILABLE", "The optimisation reported no usable KL divergence.")
        )
    return ReductionResult(
        method="tsne",
        coordinates=np.asarray(embedding, dtype=np.float64),
        params=params.model_dump() | {"method": "barnes_hut"},
        caveat=CAVEAT,
        details=TSNEDetails(
            divergence,
            int(estimator.n_iter_) + 1,
            float(estimator.learning_rate_),
        ),
        fit_ms=elapsed,
        warnings=notices,
    )
