"""Internal clustering metrics that report "unavailable" instead of a misleading number."""

from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.spatial.distance import cdist
from sklearn import config_context
from sklearn.metrics import calinski_harabasz_score, silhouette_score

from app.ml.common import (
    NOISE,
    FloatArray,
    IntArray,
    MLError,
    require_matrix,
    require_nonzero_rows,
)

Distance = Literal["euclidean", "manhattan", "cosine"]
Reason = Literal[
    "single_cluster",
    "all_noise",
    "too_few_points",
    "all_singletons",
    "coincident_centroids",
    "zero_within_dispersion",
    "degenerate_data",
    "exceeds_limit",
]

# Centroids closer than this fraction of the data's extent are treated as identical.
COINCIDENT_TOLERANCE = 1e-12
BLOCK = 512
# scikit-learn would otherwise use up to 1 GB for silhouette distance blocks, per worker.
SILHOUETTE_MEMORY_MIB = 128


@dataclass(frozen=True)
class MetricResult:
    value: float | None
    status: Literal["ok", "unavailable"]
    reason: Reason | None
    n_used: int
    n_excluded: int
    distance: Distance
    estimated: bool = False
    sample_size: int | None = None
    sample_seed: int | None = None


@dataclass(frozen=True)
class Evaluation:
    silhouette: MetricResult
    """Always Euclidean, so that runs can be compared."""
    silhouette_native: MetricResult | None
    """In the clustering's own metric, when that is not Euclidean."""
    davies_bouldin: MetricResult
    calinski_harabasz: MetricResult
    coverage_percent: float
    """Share of rows the metrics were computed on (noise is excluded)."""


def _structural_reason(X: FloatArray, labels: IntArray, n_total: int) -> Reason | None:
    n = labels.size
    if n == 0:
        return "all_noise" if n_total else "too_few_points"
    k = np.unique(labels).size
    if k < 2:
        return "single_cluster"
    if n < 3:
        return "too_few_points"
    if k >= n:
        return "all_singletons"
    if np.all(np.ptp(X, axis=0) == 0):
        return "degenerate_data"
    return None


def _silhouette(
    X: FloatArray,
    labels: IntArray,
    distance: Distance,
    excluded: int,
    max_exact: int,
    seed: int,
) -> MetricResult:
    n = labels.size
    sample = None
    if n > max_exact:
        sample = np.random.default_rng(seed).choice(n, size=max_exact, replace=False)
        X, labels = X[sample], labels[sample]
        k = np.unique(labels).size
        if k < 2 or k >= labels.size:
            return MetricResult(None, "unavailable", "exceeds_limit", n, excluded, distance)
    with config_context(working_memory=SILHOUETTE_MEMORY_MIB):
        value = float(silhouette_score(X, labels, metric=distance))
    if sample is None:
        return MetricResult(value, "ok", None, n, excluded, distance)
    return MetricResult(value, "ok", None, n, excluded, distance, True, int(sample.size), seed)


@dataclass(frozen=True)
class _Groups:
    """Per-cluster statistics, computed without a pass over the data for each cluster."""

    centroids: FloatArray
    spread: FloatArray
    """Mean distance of members to their centroid."""
    identical: bool
    """True when, within every cluster, all members are the same point."""


def _group(X: FloatArray, labels: IntArray) -> _Groups:
    order = np.argsort(labels, kind="stable")
    _, starts, counts = np.unique(labels[order], return_index=True, return_counts=True)
    members = X[order]
    centroids = np.add.reduceat(members, starts, axis=0) / counts[:, None]
    distance = np.linalg.norm(members - np.repeat(centroids, counts, axis=0), axis=1)
    highest = np.maximum.reduceat(members, starts, axis=0)
    identical = bool(np.all(highest == np.minimum.reduceat(members, starts, axis=0)))
    spread = np.zeros(counts.size) if identical else np.add.reduceat(distance, starts) / counts
    return _Groups(centroids, spread, identical)


def _davies_bouldin(X: FloatArray, groups: _Groups) -> tuple[float | None, Reason | None]:
    """Computed here: the library returns 0 (its best score) for coincident centroids.

    Works in blocks, because DBSCAN can produce many thousands of clusters.
    """
    centroids, spread = groups.centroids, groups.spread
    k = spread.size
    tolerance = COINCIDENT_TOLERANCE * float(np.ptp(X, axis=0).max())
    worst = np.empty(k)
    for start in range(0, k, BLOCK):
        stop = min(start + BLOCK, k)
        own = (np.arange(stop - start), np.arange(start, stop))
        separation = cdist(centroids[start:stop], centroids)
        separation[own] = np.inf
        if separation.min() <= tolerance:
            return None, "coincident_centroids"
        ratios = (spread[start:stop, None] + spread[None, :]) / separation
        ratios[own] = -np.inf
        worst[start:stop] = ratios.max(axis=1)
    return float(worst.mean()), None


def _calinski_harabasz(
    X: FloatArray, labels: IntArray, groups: _Groups
) -> tuple[float | None, Reason | None]:
    """Guarded: the library returns 1.0 when within-cluster dispersion is zero."""
    if groups.identical:
        return None, "zero_within_dispersion"
    return float(calinski_harabasz_score(X, labels)), None


def evaluate(
    X: FloatArray,
    labels: IntArray,
    *,
    max_exact_silhouette: int,
    distance: Distance = "euclidean",
    seed: int = 0,
) -> Evaluation:
    require_matrix(X)
    if labels.shape != (X.shape[0],):
        raise MLError("LABEL_MISMATCH", "There must be exactly one label per row.")
    covered = labels != NOISE
    used, assigned = X[covered], labels[covered]
    n, excluded = int(assigned.size), int((~covered).sum())
    reason = _structural_reason(used, assigned, labels.size)

    def unavailable(why: Reason, metric: Distance = "euclidean") -> MetricResult:
        return MetricResult(None, "unavailable", why, n, excluded, metric)

    def wrap(outcome: tuple[float | None, Reason | None]) -> MetricResult:
        value, why = outcome
        if why:
            return unavailable(why)
        return MetricResult(value, "ok", None, n, excluded, "euclidean")

    native: MetricResult | None = None
    if reason:
        silhouette = unavailable(reason)
        davies = harabasz = unavailable(reason)
        if distance != "euclidean":
            native = unavailable(reason, distance)
    else:
        silhouette = _silhouette(used, assigned, "euclidean", excluded, max_exact_silhouette, seed)
        groups = _group(used, assigned)
        davies = wrap(_davies_bouldin(used, groups))
        harabasz = wrap(_calinski_harabasz(used, assigned, groups))
        if distance != "euclidean":
            if distance == "cosine":
                require_nonzero_rows(used)
            native = _silhouette(used, assigned, distance, excluded, max_exact_silhouette, seed)
    return Evaluation(
        silhouette=silhouette,
        silhouette_native=native,
        davies_bouldin=davies,
        calinski_harabasz=harabasz,
        coverage_percent=100.0 * n / labels.size if labels.size else 0.0,
    )
