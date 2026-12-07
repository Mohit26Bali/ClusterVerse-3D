"""Agglomerative clustering; the dendrogram comes from the fitted model's own merges."""

import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import Field, model_validator
from scipy.cluster.hierarchy import dendrogram
from sklearn.cluster import AgglomerativeClustering

from app.core.config import Limits
from app.ml.clustering.base import ClusterRun
from app.ml.common import (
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

Linkage = Literal["ward", "complete", "average", "single"]
MAX_DENDROGRAM_LEAVES = 60


class HierarchicalParams(StrictModel):
    n_clusters: int = Field(ge=1)
    linkage: Linkage = "ward"
    metric: Distance = "euclidean"

    @model_validator(mode="after")
    def ward_needs_euclidean(self) -> "HierarchicalParams":
        if self.linkage == "ward" and self.metric != "euclidean":
            raise ValueError("Ward linkage requires the Euclidean metric")
        return self


@dataclass(frozen=True)
class Cut:
    """Where the tree is cut to give the requested number of clusters."""

    n_clusters: int
    last_merge_height: float
    next_merge_height: float | None
    """None when n_clusters is 1."""
    tied: bool
    """True when no distance threshold separates the two: tie-breaking decides."""


@dataclass(frozen=True)
class Dendrogram:
    icoord: list[list[float]]
    dcoord: list[list[float]]
    leaf_nodes: list[int]
    """Node id at each leaf position, left to right. Ids below n are rows."""
    leaf_sizes: list[int]
    leaf_clusters: list[int | None]
    """Cluster of each leaf; None when a truncated leaf spans several clusters."""
    truncated: bool


@dataclass(frozen=True)
class HierarchicalModel:
    linkage_matrix: FloatArray
    """SciPy format: child, child, merge height, size."""
    cut: Cut
    dendrogram: Dendrogram


def linkage_matrix(children: IntArray, heights: FloatArray) -> FloatArray:
    n = children.shape[0] + 1
    sizes = np.ones(2 * n - 1)
    for step, (a, b) in enumerate(children):
        sizes[n + step] = sizes[a] + sizes[b]
    return np.column_stack([children, heights, sizes[n:]]).astype(np.float64)


def describe_cut(Z: FloatArray, n_clusters: int) -> Cut:
    n = Z.shape[0] + 1
    applied = n - n_clusters
    below = float(Z[applied - 1, 2]) if applied > 0 else 0.0
    above = float(Z[applied, 2]) if applied < n - 1 else None
    tied = applied > 0 and above is not None and bool(np.isclose(below, above, rtol=1e-12, atol=0))
    return Cut(n_clusters, below, above, tied)


@contextmanager
def _recursion_room(depth: int) -> Iterator[None]:
    """SciPy builds dendrograms recursively; chain-shaped trees are as deep as n."""
    previous = sys.getrecursionlimit()
    sys.setrecursionlimit(max(previous, depth))
    try:
        yield
    finally:
        sys.setrecursionlimit(previous)


def _node_clusters(Z: FloatArray, labels: IntArray) -> list[int | None]:
    clusters: list[int | None] = [int(v) for v in labels]
    for a, b in Z[:, :2].astype(int):
        clusters.append(clusters[a] if clusters[a] == clusters[b] else None)
    return clusters


def build_dendrogram(
    Z: FloatArray, labels: IntArray, max_leaves: int = MAX_DENDROGRAM_LEAVES
) -> Dendrogram:
    n = Z.shape[0] + 1
    truncated = n > max_leaves
    with _recursion_room(2 * n + 1000):
        drawn = dendrogram(
            Z,
            no_plot=True,
            truncate_mode="lastp" if truncated else None,
            p=max_leaves,
        )
    leaves = [int(i) for i in drawn["leaves"]]
    clusters = _node_clusters(Z, labels)
    return Dendrogram(
        icoord=[[float(v) for v in row] for row in drawn["icoord"]],
        dcoord=[[float(v) for v in row] for row in drawn["dcoord"]],
        leaf_nodes=leaves,
        leaf_sizes=[1 if i < n else int(Z[i - n, 3]) for i in leaves],
        leaf_clusters=[clusters[i] for i in leaves],
        truncated=truncated,
    )


def run_hierarchical(
    X: FloatArray, params: HierarchicalParams, limits: Limits
) -> ClusterRun[HierarchicalModel]:
    require_matrix(X, min_rows=2)
    require_row_limit(X, limits.max_rows_hierarchical, "Hierarchical clustering")
    if params.n_clusters > X.shape[0]:
        raise MLError(
            "INVALID_PARAMETER",
            f"The number of clusters must not exceed the {X.shape[0]:,} usable rows.",
            "n_clusters",
        )
    if params.metric == "cosine":
        require_nonzero_rows(X)

    estimator = AgglomerativeClustering(
        n_clusters=params.n_clusters,
        linkage=params.linkage,
        metric=params.metric,
        compute_full_tree=True,
        compute_distances=True,
    )
    started = time.perf_counter()
    estimator.fit(X)
    elapsed = (time.perf_counter() - started) * 1000

    labels = np.asarray(estimator.labels_, dtype=np.int64)
    Z = linkage_matrix(np.asarray(estimator.children_), np.asarray(estimator.distances_))
    cut = describe_cut(Z, params.n_clusters)
    notices: list[Notice] = []
    if cut.tied:
        notices.append(
            Notice(
                "TIED_MERGE_HEIGHTS",
                "Merges on both sides of the cut have the same height. This number of clusters "
                "depends on tie-breaking, which can change with row order.",
            )
        )
    return ClusterRun(
        labels=labels,
        summary=summarise(labels),
        evaluation=evaluate(
            X, labels, max_exact_silhouette=limits.max_rows_exact_silhouette, distance=params.metric
        ),
        model=HierarchicalModel(Z, cut, build_dendrogram(Z, labels)),
        fit_ms=elapsed,
        warnings=notices,
    )
