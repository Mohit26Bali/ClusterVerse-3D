"""K-Means (scikit-learn, Lloyd) and exploration of k."""

import itertools
import time
import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import Field
from sklearn.cluster import KMeans
from sklearn.exceptions import ConvergenceWarning

from app.core.config import Limits
from app.ml.clustering.base import ClusterRun
from app.ml.common import (
    FloatArray,
    MLError,
    Notice,
    StrictModel,
    require_matrix,
    require_row_limit,
)
from app.ml.evaluation.agreement import summarise
from app.ml.evaluation.metrics import MetricResult, evaluate

# Below this distance from the chord, the inertia curve has no pronounced bend.
MIN_ELBOW_PROMINENCE = 0.1


class KMeansParams(StrictModel):
    k: int = Field(ge=1)
    init: Literal["k-means++", "random"] = "k-means++"
    n_init: int = Field(default=10, ge=1, le=100)
    max_iter: int = Field(default=300, ge=1, le=1000)
    tol: float = Field(default=1e-4, ge=0)
    random_state: int = Field(default=42, ge=0, le=2**32 - 1)


@dataclass(frozen=True)
class KMeansModel:
    centroids: FloatArray
    """One row per requested cluster, in the preprocessed feature space."""
    inertia: float
    n_iter: int
    reached_max_iter: bool
    """True means convergence is not confirmed."""
    requested_k: int


@dataclass(frozen=True)
class KSelectionPoint:
    k: int
    inertia: float
    silhouette: MetricResult
    n_iter: int
    n_clusters: int


@dataclass(frozen=True)
class KSelection:
    points: list[KSelectionPoint]
    elbow_k: int | None
    """A geometric heuristic, not an optimum. None when there is no clear bend."""
    warnings: list[Notice]


def _validate(X: FloatArray, k: int, limits: Limits) -> list[Notice]:
    require_matrix(X)
    require_row_limit(X, limits.max_rows_kmeans, "K-Means")
    if k > X.shape[0]:
        raise MLError(
            "INVALID_PARAMETER", f"k must not exceed the {X.shape[0]:,} usable rows.", "k"
        )
    distinct = np.unique(X, axis=0).shape[0]
    if k > distinct:
        return [
            Notice(
                "TOO_FEW_DISTINCT_ROWS",
                f"Only {distinct} distinct rows exist, so {k} non-empty clusters are impossible.",
            )
        ]
    return []


def _fit(X: FloatArray, params: KMeansParams) -> tuple[KMeans, float]:
    estimator = KMeans(
        n_clusters=params.k,
        init=params.init,
        n_init=params.n_init,
        max_iter=params.max_iter,
        tol=params.tol,
        random_state=params.random_state,
        algorithm="lloyd",
    )
    with warnings.catch_warnings():
        # The one expected case, duplicate rows, is reported as a Notice by _validate.
        warnings.simplefilter("ignore", ConvergenceWarning)
        started = time.perf_counter()
        estimator.fit(X)
        elapsed = (time.perf_counter() - started) * 1000
    return estimator, elapsed


def run_kmeans(X: FloatArray, params: KMeansParams, limits: Limits) -> ClusterRun[KMeansModel]:
    notices = _validate(X, params.k, limits)
    estimator, elapsed = _fit(X, params)
    labels = np.asarray(estimator.labels_, dtype=np.int64)
    reached = int(estimator.n_iter_) >= params.max_iter
    if reached:
        notices.append(
            Notice(
                "MAX_ITER_REACHED",
                "The iteration limit was reached, so convergence is not confirmed.",
            )
        )
    summary = summarise(labels)
    if summary.n_clusters < params.k:
        notices.append(
            Notice(
                "EMPTY_CLUSTERS",
                f"{summary.n_clusters} of the {params.k} requested clusters have members.",
            )
        )
    return ClusterRun(
        labels=labels,
        summary=summary,
        evaluation=evaluate(
            X,
            labels,
            max_exact_silhouette=limits.max_rows_exact_silhouette,
            seed=params.random_state,
        ),
        model=KMeansModel(
            centroids=np.asarray(estimator.cluster_centers_, dtype=np.float64),
            inertia=float(estimator.inertia_),
            n_iter=int(estimator.n_iter_),
            reached_max_iter=reached,
            requested_k=params.k,
        ),
        fit_ms=elapsed,
        warnings=notices,
    )


def find_elbow(ks: Sequence[int], inertias: Sequence[float]) -> int | None:
    """The k whose point lies furthest below the straight line joining the curve's ends."""
    if len(ks) < 3 or inertias[0] <= inertias[-1]:
        return None
    x = (np.asarray(ks, dtype=float) - ks[0]) / (ks[-1] - ks[0])
    y = (np.asarray(inertias, dtype=float) - inertias[-1]) / (inertias[0] - inertias[-1])
    below = (1.0 - x) - y
    best = int(np.argmax(below))
    return int(ks[best]) if below[best] >= MIN_ELBOW_PROMINENCE else None


def explore_k(
    X: FloatArray, k_values: Sequence[int], base: KMeansParams, limits: Limits
) -> KSelection:
    ks = sorted(set(k_values))
    if not ks or ks[0] < 1:
        raise MLError("INVALID_PARAMETER", "Provide at least one k of 1 or more.", "k_values")
    notices = _validate(X, ks[-1], limits)
    points = []
    for k in ks:
        run = run_kmeans(X, base.model_copy(update={"k": k}), limits)
        points.append(
            KSelectionPoint(
                k=k,
                inertia=run.model.inertia,
                silhouette=run.evaluation.silhouette,
                n_iter=run.model.n_iter,
                n_clusters=run.summary.n_clusters,
            )
        )
    inertias = [p.inertia for p in points]
    if any(b > a * (1 + 1e-9) for a, b in itertools.pairwise(inertias)):
        notices.append(
            Notice(
                "INERTIA_NOT_MONOTONIC",
                "Inertia rose as k increased, which means some fits stopped in poor local minima. "
                "Try more initialisations.",
            )
        )
    return KSelection(points, find_elbow(ks, inertias), notices)
