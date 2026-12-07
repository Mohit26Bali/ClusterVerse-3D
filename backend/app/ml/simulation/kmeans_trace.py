"""Lloyd's algorithm with every state recorded, checked against scikit-learn.

This is a separate, single-start run for teaching. scikit-learn does not expose the history
of its own fits, so the trace mirrors its loop (stopping rule and empty-cluster relocation)
and reports whether both reach the same result from the same starting centroids.
"""

import warnings
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import Field
from sklearn.cluster import KMeans, kmeans_plusplus
from sklearn.decomposition import PCA
from sklearn.exceptions import ConvergenceWarning

from app.core.config import Limits
from app.ml.common import (
    FloatArray,
    IntArray,
    MLError,
    StrictModel,
    require_matrix,
    require_row_limit,
)

Phase = Literal["initial", "assign", "update", "final_assign"]
StopReason = Literal["labels_unchanged", "shift_below_tolerance", "max_iter"]
PARITY_TOLERANCE = 1e-6


class KMeansTraceParams(StrictModel):
    k: int = Field(ge=1, le=20)
    init: Literal["k-means++", "random"] = "k-means++"
    initial_centroids: tuple[tuple[float, ...], ...] | None = None
    """Overrides init, for example with centroids chosen by the user."""
    max_iter: int = Field(default=100, ge=1, le=300)
    tol: float = Field(default=1e-4, ge=0)
    random_state: int = Field(default=42, ge=0, le=2**32 - 1)


@dataclass(frozen=True)
class Relocation:
    cluster: int
    row: int


@dataclass(frozen=True)
class KMeansFrame:
    phase: Phase
    iteration: int
    centroids: FloatArray
    labels: IntArray | None
    squared_distances: FloatArray | None
    """Row-to-centroid squared distances, on assignment steps."""
    inertia: float | None
    shift: float | None
    """Total squared centroid movement, on update steps."""
    relocated: list[Relocation]


@dataclass(frozen=True)
class Parity:
    matches: bool
    max_centroid_difference: float
    label_mismatches: int
    reference_iterations: int


@dataclass(frozen=True)
class TraceProjection:
    points: FloatArray
    centroids: list[FloatArray]
    """One 2D array per frame."""
    explained_variance_ratio: FloatArray | None
    """None when the data already has at most two features."""


@dataclass(frozen=True)
class KMeansTrace:
    initial_rows: list[int] | None
    frames: list[KMeansFrame]
    iterations: int
    stop_reason: StopReason
    shift_threshold: float
    parity: Parity
    projection: TraceProjection


def _squared_distances(X: FloatArray, C: FloatArray) -> FloatArray:
    return np.stack([((X - c) ** 2).sum(axis=1) for c in C], axis=1)


def _inertia(X: FloatArray, C: FloatArray, labels: IntArray) -> float:
    return float(((X - C[labels]) ** 2).sum())


def _update(X: FloatArray, C: FloatArray, labels: IntArray) -> tuple[FloatArray, list[Relocation]]:
    """Mean of each cluster. Empty clusters take the rows farthest from their centroid."""
    k = C.shape[0]
    counts = np.bincount(labels, minlength=k).astype(float)
    sums = np.zeros_like(C)
    np.add.at(sums, labels, X)
    relocated: list[Relocation] = []
    empty = np.flatnonzero(counts == 0)
    if empty.size:
        distance = ((X - C[labels]) ** 2).sum(axis=1)
        farthest = np.argpartition(distance, -empty.size)[: -empty.size - 1 : -1]
        for cluster, row in zip(empty, farthest, strict=True):
            donor = labels[row]
            sums[donor] -= X[row]
            sums[cluster] = X[row]
            counts[cluster] = 1
            counts[donor] -= 1
            relocated.append(Relocation(int(cluster), int(row)))
    updated = C.copy()
    filled = counts > 0
    updated[filled] = sums[filled] / counts[filled, None]
    return updated, relocated


def _initial(X: FloatArray, params: KMeansTraceParams) -> tuple[FloatArray, list[int] | None]:
    if params.initial_centroids is not None:
        C = np.array(params.initial_centroids, dtype=np.float64)
        if C.shape != (params.k, X.shape[1]):
            raise MLError(
                "INVALID_PARAMETER",
                f"Provide {params.k} centroids with {X.shape[1]} values each.",
                "initial_centroids",
            )
        return C, None
    if params.init == "k-means++":
        C, rows = kmeans_plusplus(X, params.k, random_state=params.random_state)
    else:
        rows = np.random.default_rng(params.random_state).choice(len(X), params.k, replace=False)
        C = X[rows]
    return np.array(C, dtype=np.float64), [int(r) for r in rows]


def _parity(
    X: FloatArray, start: FloatArray, final: KMeansFrame, params: KMeansTraceParams
) -> Parity:
    estimator = KMeans(
        n_clusters=params.k,
        init=start,
        n_init=1,
        max_iter=params.max_iter,
        tol=params.tol,
        algorithm="lloyd",
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        estimator.fit(X)
    assert final.labels is not None
    difference = float(np.abs(estimator.cluster_centers_ - final.centroids).max())
    mismatches = int((estimator.labels_ != final.labels).sum())
    allowed = PARITY_TOLERANCE * max(1.0, float(np.abs(X).max()))
    return Parity(
        difference <= allowed and mismatches == 0, difference, mismatches, int(estimator.n_iter_)
    )


def _project(X: FloatArray, frames: list[KMeansFrame]) -> TraceProjection:
    if X.shape[1] <= 2:
        pad = 2 - X.shape[1]
        return TraceProjection(
            np.pad(X, ((0, 0), (0, pad))),
            [np.pad(f.centroids, ((0, 0), (0, pad))) for f in frames],
            None,
        )
    pca = PCA(n_components=2, svd_solver="full").fit(X)
    return TraceProjection(
        pca.transform(X),
        [pca.transform(f.centroids) for f in frames],
        np.asarray(pca.explained_variance_ratio_),
    )


def trace_kmeans(X: FloatArray, params: KMeansTraceParams, limits: Limits) -> KMeansTrace:
    require_matrix(X)
    require_row_limit(X, limits.max_rows_kmeans_simulator, "The K-Means simulator")
    if params.k > X.shape[0]:
        raise MLError("INVALID_PARAMETER", "k must not exceed the number of rows.", "k")
    start, initial_rows = _initial(X, params)
    threshold = float(np.var(X, axis=0).mean() * params.tol)
    frames = [KMeansFrame("initial", 0, start, None, None, None, None, [])]

    def assign(phase: Phase, iteration: int, C: FloatArray) -> IntArray:
        distances = _squared_distances(X, C)
        labels = distances.argmin(axis=1).astype(np.int64)
        frames.append(
            KMeansFrame(phase, iteration, C, labels, distances, _inertia(X, C, labels), None, [])
        )
        return labels

    C = start
    previous: IntArray | None = None
    stop: StopReason = "max_iter"
    iteration = 0
    for iteration in range(1, params.max_iter + 1):
        labels = assign("assign", iteration, C)
        if previous is not None and np.array_equal(labels, previous):
            stop = "labels_unchanged"
            break
        updated, relocated = _update(X, C, labels)
        shift = float(((updated - C) ** 2).sum())
        C = updated
        frames.append(
            KMeansFrame(
                "update", iteration, C, labels, None, _inertia(X, C, labels), shift, relocated
            )
        )
        previous = labels
        if shift <= threshold:
            stop = "shift_below_tolerance"
            break
    if stop != "labels_unchanged":
        # As in scikit-learn: labels must match the final centroids.
        assign("final_assign", iteration, C)

    return KMeansTrace(
        initial_rows=initial_rows,
        frames=frames,
        iterations=iteration,
        stop_reason=stop,
        shift_threshold=threshold,
        parity=_parity(X, start, frames[-1], params),
        projection=_project(X, frames),
    )
