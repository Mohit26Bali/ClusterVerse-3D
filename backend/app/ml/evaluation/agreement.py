"""Cluster summaries, agreement between partitions and display-only label alignment."""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment
from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score

from app.ml.common import NOISE, IntArray, MLError

MAX_ALIGNMENT_CELLS = 1_000_000


@dataclass(frozen=True)
class ClusterSummary:
    n_clusters: int
    noise_count: int
    noise_percent: float
    sizes: dict[int, int]
    """Cluster id to member count. Noise is never listed as a cluster."""


@dataclass(frozen=True)
class Agreement:
    ari: float | None
    nmi: float | None
    n_used: int
    n_excluded: int


def summarise(labels: IntArray) -> ClusterSummary:
    ids, counts = np.unique(labels[labels != NOISE], return_counts=True)
    noise = int((labels == NOISE).sum())
    return ClusterSummary(
        n_clusters=int(ids.size),
        noise_count=noise,
        noise_percent=100.0 * noise / labels.size if labels.size else 0.0,
        sizes={int(i): int(c) for i, c in zip(ids, counts, strict=True)},
    )


def agreement(a: IntArray, b: IntArray) -> Agreement:
    """ARI and NMI over rows that neither side marked as noise or left unlabelled (-1)."""
    if a.shape != b.shape:
        raise MLError("LABEL_MISMATCH", "The two label sets cover different rows.")
    both = (a != NOISE) & (b != NOISE)
    n = int(both.sum())
    excluded = int(a.size - n)
    if n < 2:
        return Agreement(None, None, n, excluded)
    return Agreement(
        float(adjusted_rand_score(a[both], b[both])),
        float(normalized_mutual_info_score(a[both], b[both])),
        n,
        excluded,
    )


def align_labels(reference: IntArray, labels: IntArray) -> dict[int, int]:
    """Map cluster ids of `labels` to display ids that overlap best with `reference`.

    Used only to colour views consistently. Stored labels are never changed, and a
    shared colour does not mean two clusters are the same thing.
    """
    if reference.shape != labels.shape:
        raise MLError("LABEL_MISMATCH", "The two label sets cover different rows.")
    own = [int(i) for i in np.unique(labels) if i != NOISE]
    other = [int(i) for i in np.unique(reference) if i != NOISE]
    mapping: dict[int, int] = {}
    if len(own) * len(other) <= MAX_ALIGNMENT_CELLS:
        overlap = np.zeros((len(own), len(other)), dtype=np.int64)
        both = (labels != NOISE) & (reference != NOISE)
        np.add.at(
            overlap,
            (np.searchsorted(own, labels[both]), np.searchsorted(other, reference[both])),
            1,
        )
        rows, cols = linear_sum_assignment(overlap, maximize=True)
        mapping = {own[r]: other[c] for r, c in zip(rows, cols, strict=True) if overlap[r, c] > 0}
    else:
        # Far more clusters than there are colours: matching them would cost much and show little.
        mapping = {cluster: cluster for cluster in own}
    taken = set(mapping.values())
    reserved = set(other)
    spare = 0
    for cluster in own:
        if cluster not in mapping:
            while spare in taken or spare in reserved:
                spare += 1
            mapping[cluster] = spare
            taken.add(spare)
    mapping[NOISE] = NOISE
    return mapping
