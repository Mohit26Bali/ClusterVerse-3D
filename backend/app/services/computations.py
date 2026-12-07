"""Work executed inside worker processes: load, preprocess, compute, serialise."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.core.config import Limits
from app.core.versions import library_versions
from app.ml.clustering.base import ClusterRun
from app.ml.clustering.dbscan import DBSCANModel, k_distance
from app.ml.clustering.hierarchical import HierarchicalModel
from app.ml.clustering.kmeans import KMeansModel, explore_k
from app.ml.common import FloatArray, IntArray, MLError, Notice
from app.ml.comparison import AlgorithmSpec, compare, run_algorithm
from app.ml.ingestion.csv_reader import CsvOptions, ParsedDataset
from app.ml.ingestion.reader import parse_dataset
from app.ml.preprocessing.pipeline import PreprocessedData, preprocess
from app.ml.reduction.pca import PCAParams, run_pca
from app.ml.reduction.spec import run_reduction
from app.ml.simulation.dbscan_trace import trace_dbscan
from app.ml.simulation.hierarchical_trace import trace_hierarchical
from app.ml.simulation.kmeans_trace import trace_kmeans
from app.schemas import analysis, results
from app.schemas.common import ApiWarning

Progress = Callable[[str], None]

REDUCED_SPACE_WARNING = Notice(
    "CLUSTERED_ON_PROJECTION",
    "Clusters were found in projected coordinates, not in the original feature space. This is a "
    "different mathematical problem, and the metrics describe the projection.",
)


@dataclass(frozen=True)
class Task:
    """Everything a worker needs. The dataset is read from disk, not passed between processes."""

    kind: str
    request: dict[str, Any]
    data_path: str
    csv_options: dict[str, Any]
    limits: dict[str, Any]


@dataclass(frozen=True)
class Prepared:
    parsed: ParsedDataset
    data: PreprocessedData
    X: FloatArray
    row_indices: IntArray
    warnings: list[Notice]
    sampling: analysis.Sampling | None
    limits: Limits
    threads: int


@lru_cache(maxsize=2)
def _load(path: str, options: str, limits: str, modified: float) -> ParsedDataset:
    return parse_dataset(
        Path(path).read_bytes(),
        CsvOptions.model_validate_json(options),
        Limits.model_validate_json(limits),
    )


def _prepare(
    task: Task, request: analysis.DataRequest, threads: int, progress: Progress
) -> Prepared:
    limits = Limits.model_validate(task.limits)
    progress("loading data")
    path = Path(task.data_path)
    if not path.exists():
        raise MLError("DATASET_GONE", "The dataset was deleted or has expired. Upload it again.")
    parsed = _load(
        task.data_path,
        CsvOptions.model_validate(task.csv_options).model_dump_json(),
        limits.model_dump_json(),
        path.stat().st_mtime,
    )
    progress("preprocessing")
    data = preprocess(parsed, request.preprocessing)
    X, rows, notices = data.X, data.row_indices, list(data.warnings)
    sampling = request.sampling
    if sampling is not None and sampling.size >= len(X):
        notices.append(
            Notice(
                "SAMPLE_NOT_NEEDED", "The sample size covers every usable row; none were left out."
            )
        )
        sampling = None
    if sampling is not None:
        chosen = np.sort(
            np.random.default_rng(sampling.seed).choice(len(X), sampling.size, replace=False)
        )
        notices.append(
            Notice(
                "ROWS_SAMPLED",
                f"A random sample of {sampling.size:,} of {len(X):,} usable rows was used "
                f"(seed {sampling.seed}).",
            )
        )
        X, rows = X[chosen], rows[chosen]
    return Prepared(parsed, data, X, rows, notices, sampling, limits, threads)


def _context(
    request: analysis.DataRequest, prepared: Prepared, space: Any = None
) -> results.DataContext:
    reduced = isinstance(space, analysis.ReducedSpace)
    warnings = [*prepared.warnings, *([REDUCED_SPACE_WARNING] if reduced else [])]
    return results.DataContext(
        dataset_id=request.dataset_id,
        fingerprint=f"sha256:{prepared.parsed.content_sha256}",
        features=prepared.data.features,
        row_indices=prepared.row_indices,
        preprocessing_report=results.PreprocessingReportOut.model_validate(prepared.data.report),
        sampling=prepared.sampling,
        space="reduced" if reduced else "feature",
        reduction=space.reduction if reduced else None,
        threads=prepared.threads,
        versions=library_versions(),
        warnings=[ApiWarning.model_validate(n) for n in warnings],
    )


def _clustering_matrix(prepared: Prepared, space: Any, progress: Progress) -> FloatArray:
    if not isinstance(space, analysis.ReducedSpace):
        return prepared.X
    progress("projecting")
    return run_reduction(prepared.X, space.reduction, prepared.limits).coordinates


def _run_out(
    spec: AlgorithmSpec, run: ClusterRun[Any], prepared: Prepared, reduced: bool
) -> results.RunOut:
    model = run.model
    out: results.KMeansModelOut | results.DBSCANModelOut | results.HierarchicalModelOut
    if isinstance(model, KMeansModel):
        out = results.KMeansModelOut(
            type="kmeans",
            centroids=model.centroids,
            centroids_original=None
            if reduced
            else prepared.data.to_original_units(model.centroids),
            inertia=model.inertia,
            n_iter=model.n_iter,
            reached_max_iter=model.reached_max_iter,
            requested_k=model.requested_k,
        )
    elif isinstance(model, DBSCANModel):
        out = results.DBSCANModelOut(
            type="dbscan",
            roles=model.roles,
            n_core=model.n_core,
            n_border=model.n_border,
            ambiguous_border=model.ambiguous_border,
        )
    else:
        assert isinstance(model, HierarchicalModel)
        out = results.HierarchicalModelOut(
            type="hierarchical",
            linkage_matrix=model.linkage_matrix,
            cut=results.CutOut.model_validate(model.cut),
            dendrogram=results.DendrogramOut.model_validate(model.dendrogram),
        )
    return results.RunOut(
        algorithm=spec,
        labels=run.labels,
        summary=results.SummaryOut.model_validate(run.summary),
        evaluation=results.EvaluationOut.model_validate(run.evaluation),
        model=out,
        fit_ms=run.fit_ms,
        warnings=[ApiWarning.model_validate(n) for n in run.warnings],
    )


def _reference_labels(prepared: Prepared, column: str) -> IntArray:
    if prepared.parsed.column(column) is None:
        raise MLError(
            "UNKNOWN_FEATURE", f"There is no column named '{column}'.", "reference_column"
        )
    values = prepared.parsed.frame[column].iloc[prepared.row_indices]
    codes, _ = pd.factorize(values)
    return np.asarray(codes, dtype=np.int64)


def _cluster(task: Task, threads: int, progress: Progress) -> results.ClusterRunResult:
    request = analysis.ClusterRequest.model_validate(task.request)
    prepared = _prepare(task, request, threads, progress)
    X = _clustering_matrix(prepared, request.space, progress)
    progress("clustering")
    run = run_algorithm(X, request.algorithm, prepared.limits)
    reduced = request.space.type == "reduced"
    return results.ClusterRunResult(
        kind="cluster_run",
        context=_context(request, prepared, request.space),
        run=_run_out(request.algorithm, run, prepared, reduced),
    )


def _compare(task: Task, threads: int, progress: Progress) -> results.ComparisonResult:
    request = analysis.CompareRequest.model_validate(task.request)
    prepared = _prepare(task, request, threads, progress)
    X = _clustering_matrix(prepared, request.space, progress)
    reference = (
        _reference_labels(prepared, request.reference_column) if request.reference_column else None
    )
    progress("clustering")
    outcome = compare(X, request.algorithms, prepared.limits, reference)
    reduced = request.space.type == "reduced"
    return results.ComparisonResult(
        kind="comparison",
        context=_context(request, prepared, request.space),
        runs=[
            _run_out(spec, run, prepared, reduced)
            for spec, run in zip(request.algorithms, outcome.runs, strict=True)
        ],
        common_rows=outcome.common_rows,
        common_evaluations=[
            results.EvaluationOut.model_validate(e) for e in outcome.common_evaluations
        ],
        pairs=[results.PairOut.model_validate(p) for p in outcome.pairs],
        reference_column=request.reference_column,
        external=None
        if outcome.external is None
        else [results.AgreementOut.model_validate(a) for a in outcome.external],
        colour_maps=outcome.colour_maps,
        warnings=[ApiWarning.model_validate(n) for n in outcome.warnings],
    )


def _k_selection(task: Task, threads: int, progress: Progress) -> results.KSelectionResult:
    request = analysis.KSelectionRequest.model_validate(task.request)
    prepared = _prepare(task, request, threads, progress)
    progress("exploring k")
    selection = explore_k(
        prepared.X, range(request.k_min, request.k_max + 1), request.base_params(), prepared.limits
    )
    return results.KSelectionResult(
        kind="k_selection",
        context=_context(request, prepared),
        points=[results.KPointOut.model_validate(p) for p in selection.points],
        elbow_k=selection.elbow_k,
        warnings=[ApiWarning.model_validate(n) for n in selection.warnings],
    )


def _k_distance(task: Task, threads: int, progress: Progress) -> results.KDistanceResult:
    request = analysis.KDistanceRequest.model_validate(task.request)
    prepared = _prepare(task, request, threads, progress)
    progress("measuring neighbour distances")
    curve = k_distance(prepared.X, request.min_samples, request.metric, prepared.limits)
    return results.KDistanceResult(
        kind="k_distance",
        context=_context(request, prepared),
        distances=curve.distances,
        k=curve.k,
        metric=curve.metric,
    )


def _reduce(task: Task, threads: int, progress: Progress) -> results.ReductionOut:
    request = analysis.ReduceRequest.model_validate(task.request)
    prepared = _prepare(task, request, threads, progress)
    progress("projecting")
    outcome = run_reduction(prepared.X, request.reduction, prepared.limits)
    return results.ReductionOut(
        kind="reduction",
        context=_context(request, prepared),
        method=outcome.method,
        coordinates=outcome.coordinates,
        params=outcome.params,
        caveat=outcome.caveat,
        pca=results.PCAOut.model_validate(outcome.details) if outcome.method == "pca" else None,
        tsne=results.TSNEOut.model_validate(outcome.details) if outcome.method == "tsne" else None,
        fit_ms=outcome.fit_ms,
        warnings=[ApiWarning.model_validate(n) for n in outcome.warnings],
    )


def _points(task: Task, threads: int, progress: Progress) -> results.PointsResult:
    request = analysis.PointsRequest.model_validate(task.request)
    prepared = _prepare(task, request, threads, progress)
    features, X = prepared.data.features, prepared.X
    overlay = None
    if request.overlay:
        if any(len(row) != X.shape[1] for row in request.overlay):
            raise MLError(
                "INVALID_PARAMETER", f"Overlay points need {X.shape[1]} values each.", "overlay"
            )
        overlay = np.array(request.overlay, dtype=np.float64)
    ratio = None
    caveat: str | None
    if isinstance(request.view, analysis.FeatureView):
        unknown = [a for a in request.view.axes if a not in features]
        if unknown:
            raise MLError(
                "UNKNOWN_FEATURE",
                f"'{unknown[0]}' is not among the features in use.",
                "view.axes",
            )
        columns = [features.index(a) for a in request.view.axes]
        coordinates = X[:, columns]
        overlay = None if overlay is None else overlay[:, columns]
        labels = list(request.view.axes)
        hidden = len(features) - len(set(columns))
        caveat = (
            f"{hidden} feature(s) used for clustering are not shown, so apparent distances here "
            "leave them out."
            if hidden
            else None
        )
    else:
        progress("projecting")
        outcome = run_pca(X, PCAParams(n_components=request.view.n_components))
        coordinates = outcome.coordinates
        overlay = None if overlay is None else outcome.details.project(overlay)
        ratio = outcome.details.explained_variance_ratio[: request.view.n_components]
        labels = [f"PC{i + 1} ({r:.1%})" for i, r in enumerate(ratio)]
        caveat = outcome.caveat
    return results.PointsResult(
        kind="points",
        context=_context(request, prepared),
        axis_labels=labels,
        coordinates=coordinates,
        overlay=overlay,
        explained_variance_ratio=ratio,
        caveat=caveat,
    )


def _kmeans_trace(task: Task, threads: int, progress: Progress) -> results.KMeansTraceResult:
    request = analysis.KMeansTraceRequest.model_validate(task.request)
    prepared = _prepare(task, request, threads, progress)
    progress("tracing")
    trace = trace_kmeans(prepared.X, request.params, prepared.limits)
    return results.KMeansTraceResult(
        kind="kmeans_trace",
        context=_context(request, prepared),
        points=prepared.X,
        trace=results.KMeansTraceOut.model_validate(trace),
    )


def _dbscan_trace(task: Task, threads: int, progress: Progress) -> results.DBSCANTraceResult:
    request = analysis.DBSCANTraceRequest.model_validate(task.request)
    prepared = _prepare(task, request, threads, progress)
    progress("tracing")
    trace = trace_dbscan(prepared.X, request.params, prepared.limits)
    return results.DBSCANTraceResult(
        kind="dbscan_trace",
        context=_context(request, prepared),
        points=prepared.X,
        trace=results.DBSCANTraceOut.model_validate(trace),
    )


def _hierarchical_trace(
    task: Task, threads: int, progress: Progress
) -> results.HierarchicalTraceResult:
    request = analysis.HierarchicalTraceRequest.model_validate(task.request)
    prepared = _prepare(task, request, threads, progress)
    progress("tracing")
    trace = trace_hierarchical(prepared.X, request.params, prepared.limits)
    return results.HierarchicalTraceResult(
        kind="hierarchical_trace",
        context=_context(request, prepared),
        points=prepared.X,
        trace=results.HierarchicalTraceOut.model_validate(trace),
    )


HANDLERS: dict[str, Callable[[Task, int, Progress], results.Out]] = {
    "cluster_run": _cluster,
    "comparison": _compare,
    "k_selection": _k_selection,
    "k_distance": _k_distance,
    "reduction": _reduce,
    "points": _points,
    "kmeans_trace": _kmeans_trace,
    "dbscan_trace": _dbscan_trace,
    "hierarchical_trace": _hierarchical_trace,
}


def execute(task: Task, threads: int, progress: Progress) -> dict[str, Any]:
    return HANDLERS[task.kind](task, threads, progress).model_dump(mode="json")
