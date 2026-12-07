"""DBSCAN cluster expansion, step by step, checked against scikit-learn."""

from collections import deque
from dataclasses import dataclass
from typing import Literal

import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.neighbors import NearestNeighbors

from app.core.config import Limits
from app.ml.clustering.dbscan import DBSCANParams
from app.ml.common import (
    NOISE,
    FloatArray,
    IntArray,
    require_matrix,
    require_nonzero_rows,
    require_row_limit,
)

EventType = Literal["not_core", "start_cluster", "expand"]


@dataclass(frozen=True)
class DBSCANEvent:
    type: EventType
    row: int
    cluster: int | None
    neighbours: list[int]
    """Rows within eps, including the row itself."""
    added_core: list[int]
    added_border: list[int]


@dataclass(frozen=True)
class DBSCANTrace:
    events: list[DBSCANEvent]
    is_core: list[bool]
    labels: IntArray
    matches_reference: bool


def trace_dbscan(X: FloatArray, params: DBSCANParams, limits: Limits) -> DBSCANTrace:
    require_matrix(X)
    require_row_limit(X, limits.max_rows_dbscan_simulator, "The DBSCAN simulator")
    if params.metric == "cosine":
        require_nonzero_rows(X)
    index = NearestNeighbors(radius=params.eps, metric=params.metric).fit(X)
    found = index.radius_neighbors(X, return_distance=False)
    neighbours = [sorted(int(i) for i in f) for f in found]
    core = [len(f) >= params.min_samples for f in neighbours]

    labels = np.full(len(X), NOISE, dtype=np.int64)
    events: list[DBSCANEvent] = []
    cluster = 0
    for seed in range(len(X)):
        if labels[seed] != NOISE:
            continue
        if not core[seed]:
            # Unassigned for now; a later cluster may still claim it as a border point.
            events.append(DBSCANEvent("not_core", seed, None, neighbours[seed], [], []))
            continue
        labels[seed] = cluster
        events.append(DBSCANEvent("start_cluster", seed, cluster, neighbours[seed], [], []))
        queue = deque([seed])
        while queue:
            row = queue.popleft()
            new = [i for i in neighbours[row] if labels[i] == NOISE]
            labels[new] = cluster
            added_core = [i for i in new if core[i]]
            queue.extend(added_core)
            events.append(
                DBSCANEvent(
                    "expand",
                    row,
                    cluster,
                    neighbours[row],
                    added_core,
                    [i for i in new if not core[i]],
                )
            )
        cluster += 1

    reference = DBSCAN(eps=params.eps, min_samples=params.min_samples, metric=params.metric).fit(X)
    return DBSCANTrace(events, core, labels, bool(np.array_equal(labels, reference.labels_)))
