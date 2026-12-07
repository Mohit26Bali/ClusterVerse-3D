"""DBSCAN with point roles, ambiguity detection, a memory preflight and the k-distance curve."""

import time
from dataclasses import dataclass
from typing import Literal

import numpy as np
import numpy.typing as npt
from pydantic import Field
from sklearn.cluster import DBSCAN
from sklearn.neighbors import NearestNeighbors

from app.core.config import Limits
from app.ml.clustering.base import ClusterRun
from app.ml.common import (
    NOISE,
    FloatArray,
    IntArray,
    MLError,
    Notice,
    StrictModel,
    require_matrix,
    require_nonzero_rows,
    require_row_limit,
)
from app.ml.evaluation.agreement import summarise
from app.ml.evaluation.metrics import Distance, evaluate

PREFLIGHT_SAMPLE = 500
HIGH_DIMENSION = 15

PointRole = Literal["core", "border", "noise"]


class DBSCANParams(StrictModel):
    eps: float = Field(gt=0)
    min_samples: int = Field(ge=1)
    """Neighbourhood size that makes a point core. The point itself is counted."""
    metric: Distance = "euclidean"


@dataclass(frozen=True)
class DBSCANModel:
    roles: npt.NDArray[np.str_]
    n_core: int
    n_border: int
    ambiguous_border: IntArray
    """Border rows within eps of core points from several clusters: row order decides."""


@dataclass(frozen=True)
class KDistanceCurve:
    distances: FloatArray
    """Sorted distance to the k-th nearest point, counting the point itself."""
    k: int
    metric: Distance


def _validate(X: FloatArray, metric: Distance, limits: Limits) -> None:
    require_matrix(X)
    require_row_limit(X, limits.max_rows_dbscan, "DBSCAN")
    if metric == "cosine":
        require_nonzero_rows(X)


def _preflight(X: FloatArray, params: DBSCANParams, limits: Limits) -> None:
    """Estimate the stored neighbour pairs from a sample before fitting."""
    n = X.shape[0]
    if n * n <= limits.max_neighbor_pairs:
        return
    sample = np.random.default_rng(0).choice(n, size=min(n, PREFLIGHT_SAMPLE), replace=False)
    index = NearestNeighbors(metric=params.metric).fit(X)
    found = index.radius_neighbors(X[sample], radius=params.eps, return_distance=False)
    estimate = float(np.mean([len(f) for f in found])) * n
    if estimate > limits.max_neighbor_pairs:
        raise MLError(
            "NEIGHBOURHOOD_TOO_LARGE",
            f"This eps would need about {estimate:,.0f} neighbour pairs in memory (limit "
            f"{limits.max_neighbor_pairs:,}). Use a smaller eps or fewer rows.",
            "eps",
        )


def _ambiguous_borders(
    X: FloatArray, labels: IntArray, core: IntArray, border: IntArray, params: DBSCANParams
) -> IntArray:
    if core.size == 0 or border.size == 0:
        return np.empty(0, dtype=np.int64)
    index = NearestNeighbors(metric=params.metric).fit(X[core])
    found = index.radius_neighbors(X[border], radius=params.eps, return_distance=False)
    several = [np.unique(labels[core[f]]).size > 1 for f in found]
    return np.asarray(border[np.array(several, dtype=bool)], dtype=np.int64)


def run_dbscan(X: FloatArray, params: DBSCANParams, limits: Limits) -> ClusterRun[DBSCANModel]:
    _validate(X, params.metric, limits)
    _preflight(X, params, limits)
    notices: list[Notice] = []
    if params.min_samples > X.shape[0]:
        notices.append(
            Notice("MIN_SAMPLES_ABOVE_ROWS", "min_samples exceeds the row count: all noise.")
        )
    if params.min_samples <= 2:
        notices.append(
            Notice(
                "LOW_MIN_SAMPLES",
                "With min_samples of 1 or 2 almost any pair forms a cluster; density means little.",
            )
        )
    if X.shape[1] > HIGH_DIMENSION:
        notices.append(
            Notice(
                "HIGH_DIMENSION",
                f"With {X.shape[1]} features, distances tend to look alike and eps is hard to set.",
            )
        )
    if params.metric == "cosine" and params.eps >= 2:
        notices.append(
            Notice(
                "EPS_COVERS_ALL", "Cosine distance never exceeds 2, so every point is a neighbour."
            )
        )

    estimator = DBSCAN(eps=params.eps, min_samples=params.min_samples, metric=params.metric)
    started = time.perf_counter()
    estimator.fit(X)
    elapsed = (time.perf_counter() - started) * 1000
    labels = np.asarray(estimator.labels_, dtype=np.int64)

    is_core = np.zeros(X.shape[0], dtype=bool)
    is_core[estimator.core_sample_indices_] = True
    is_border = (labels != NOISE) & ~is_core
    roles = np.where(is_core, "core", np.where(is_border, "border", "noise"))
    ambiguous = _ambiguous_borders(
        X, labels, np.flatnonzero(is_core), np.flatnonzero(is_border), params
    )
    if ambiguous.size:
        notices.append(
            Notice(
                "AMBIGUOUS_BORDER_POINTS",
                f"{ambiguous.size} border point(s) touch more than one cluster; their assignment "
                "depends on row order.",
            )
        )
    summary = summarise(labels)
    if summary.n_clusters == 0:
        notices.append(
            Notice("NO_CLUSTERS", "Every point is noise at these settings. This is a valid result.")
        )
    return ClusterRun(
        labels=labels,
        summary=summary,
        evaluation=evaluate(
            X, labels, max_exact_silhouette=limits.max_rows_exact_silhouette, distance=params.metric
        ),
        model=DBSCANModel(
            roles=roles,
            n_core=int(is_core.sum()),
            n_border=int(is_border.sum()),
            ambiguous_border=ambiguous.astype(np.int64),
        ),
        fit_ms=elapsed,
        warnings=notices,
    )


def k_distance(X: FloatArray, min_samples: int, metric: Distance, limits: Limits) -> KDistanceCurve:
    """A point is core exactly when its value here is at most eps."""
    _validate(X, metric, limits)
    if not 1 <= min_samples <= X.shape[0]:
        raise MLError(
            "INVALID_PARAMETER",
            f"min_samples must be between 1 and {X.shape[0]:,} for this curve.",
            "min_samples",
        )
    if X.shape[0] * min_samples > limits.max_neighbor_pairs:
        raise MLError(
            "NEIGHBOURHOOD_TOO_LARGE", "min_samples is too large for this many rows.", "min_samples"
        )
    index = NearestNeighbors(n_neighbors=min_samples, metric=metric).fit(X)
    distances, _ = index.kneighbors(X)
    return KDistanceCurve(np.sort(distances[:, -1]), min_samples, metric)
