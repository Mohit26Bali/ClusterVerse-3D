"""Merge-by-merge view of a fitted agglomerative tree, for small samples."""

from dataclasses import dataclass

import numpy as np
from scipy.spatial.distance import cdist

from app.core.config import Limits
from app.ml.clustering.hierarchical import (
    Dendrogram,
    HierarchicalParams,
    run_hierarchical,
)
from app.ml.common import FloatArray, IntArray, require_matrix, require_row_limit

FORMULAS = {
    "single": "d(A, B) = min d(a, b) over a in A, b in B",
    "complete": "d(A, B) = max d(a, b) over a in A, b in B",
    "average": "d(A, B) = mean d(a, b) over a in A, b in B",
    "ward": "d(A, B) = sqrt(2 |A||B| / (|A| + |B|)) * ||mean(A) - mean(B)||",
}


@dataclass(frozen=True)
class MergeStep:
    left: int
    right: int
    node: int
    height: float
    members: list[int]
    labels_after: IntArray
    """Cluster of every row after this merge; cutting here gives n_clusters_after."""
    n_clusters_after: int


@dataclass(frozen=True)
class HierarchicalTrace:
    distances: FloatArray
    """Pairwise distances between rows."""
    initial_labels: IntArray
    steps: list[MergeStep]
    dendrogram: Dendrogram
    formula: str


def _relabel(owner: list[int]) -> IntArray:
    """Number clusters 0, 1, ... in order of their first row."""
    ids: dict[int, int] = {}
    return np.array([ids.setdefault(node, len(ids)) for node in owner], dtype=np.int64)


def trace_hierarchical(
    X: FloatArray, params: HierarchicalParams, limits: Limits
) -> HierarchicalTrace:
    require_matrix(X, min_rows=2)
    require_row_limit(X, limits.max_rows_hierarchical_simulator, "The hierarchical simulator")
    run = run_hierarchical(X, params.model_copy(update={"n_clusters": 1}), limits)
    Z = run.model.linkage_matrix
    n = len(X)
    members: dict[int, list[int]] = {i: [i] for i in range(n)}
    owner = list(range(n))
    steps = []
    for step, (a, b, height, _) in enumerate(Z):
        left, right, node = int(a), int(b), n + step
        members[node] = sorted(members.pop(left) + members.pop(right))
        for row in members[node]:
            owner[row] = node
        steps.append(
            MergeStep(
                left,
                right,
                node,
                float(height),
                members[node],
                _relabel(owner),
                n - step - 1,
            )
        )
    metric = "cityblock" if params.metric == "manhattan" else params.metric
    return HierarchicalTrace(
        distances=cdist(X, X, metric),
        initial_labels=np.arange(n, dtype=np.int64),
        steps=steps,
        dendrogram=run.model.dendrogram,
        formula=FORMULAS[params.linkage],
    )
