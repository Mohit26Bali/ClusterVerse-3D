"""Run algorithms on one shared matrix and compare them without declaring a winner."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Literal

import numpy as np
from pydantic import Field

from app.core.config import Limits
from app.ml.clustering.base import ClusterRun
from app.ml.clustering.dbscan import DBSCANParams, run_dbscan
from app.ml.clustering.hierarchical import HierarchicalParams, run_hierarchical
from app.ml.clustering.kmeans import KMeansParams, run_kmeans
from app.ml.common import NOISE, FloatArray, IntArray, MLError, Notice, StrictModel
from app.ml.evaluation.agreement import Agreement, agreement, align_labels
from app.ml.evaluation.metrics import Evaluation, evaluate


class KMeansSpec(StrictModel):
    name: Literal["kmeans"]
    params: KMeansParams


class DBSCANSpec(StrictModel):
    name: Literal["dbscan"]
    params: DBSCANParams


class HierarchicalSpec(StrictModel):
    name: Literal["hierarchical"]
    params: HierarchicalParams


AlgorithmSpec = Annotated[KMeansSpec | DBSCANSpec | HierarchicalSpec, Field(discriminator="name")]


@dataclass(frozen=True)
class PairAgreement:
    first: int
    second: int
    agreement: Agreement


@dataclass(frozen=True)
class Comparison:
    runs: list[ClusterRun[Any]]
    common_rows: int
    """Rows that no run marked as noise."""
    common_evaluations: list[Evaluation]
    """Every run evaluated on those rows only."""
    pairs: list[PairAgreement]
    external: list[Agreement] | None
    """Agreement with a held-out label column, if one was given."""
    colour_maps: list[dict[int, int]]
    """Per run: cluster id to display id, aligned with the first run."""
    warnings: list[Notice]


def run_algorithm(X: FloatArray, spec: AlgorithmSpec, limits: Limits) -> ClusterRun[Any]:
    if isinstance(spec, KMeansSpec):
        return run_kmeans(X, spec.params, limits)
    if isinstance(spec, DBSCANSpec):
        return run_dbscan(X, spec.params, limits)
    return run_hierarchical(X, spec.params, limits)


def compare(
    X: FloatArray,
    specs: Sequence[AlgorithmSpec],
    limits: Limits,
    reference_labels: IntArray | None = None,
) -> Comparison:
    if not specs:
        raise MLError("INVALID_PARAMETER", "Choose at least one algorithm.", "algorithms")
    runs = [run_algorithm(X, spec, limits) for spec in specs]
    common = np.logical_and.reduce([run.labels != NOISE for run in runs])
    notices = []
    if not common.all():
        notices.append(
            Notice(
                "COMMON_SUBSET_IS_SELECTIVE",
                f"The common-subset view uses {int(common.sum())} of {len(X)} rows: those no "
                "algorithm marked as noise. That subset was chosen by the algorithms themselves.",
            )
        )
    common_evaluations = [
        evaluate(
            X,
            np.where(common, run.labels, NOISE),
            max_exact_silhouette=limits.max_rows_exact_silhouette,
        )
        for run in runs
    ]
    pairs = [
        PairAgreement(i, j, agreement(runs[i].labels, runs[j].labels))
        for i in range(len(runs))
        for j in range(i + 1, len(runs))
    ]
    external = None
    if reference_labels is not None:
        external = [agreement(reference_labels, run.labels) for run in runs]
    return Comparison(
        runs=runs,
        common_rows=int(common.sum()),
        common_evaluations=common_evaluations,
        pairs=pairs,
        external=external,
        colour_maps=[align_labels(runs[0].labels, run.labels) for run in runs],
        warnings=notices,
    )
