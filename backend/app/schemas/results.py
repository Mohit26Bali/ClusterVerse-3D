"""Computation results as sent to the client. Non-finite numbers become null."""

from typing import Annotated, Any, Literal

import numpy as np
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.ml.comparison import AlgorithmSpec
from app.ml.reduction.spec import ReductionSpec
from app.schemas.analysis import Sampling
from app.schemas.common import ApiWarning


def jsonable(value: Any) -> Any:
    """Turn arrays into lists, replacing NaN and infinity with None."""
    if not isinstance(value, np.ndarray):
        return value
    if value.dtype.kind == "f" and not np.isfinite(value).all():
        cleaned = value.astype(object)
        cleaned[~np.isfinite(value)] = None
        return cleaned.tolist()
    return value.tolist()


FloatList = Annotated[list[float | None], BeforeValidator(jsonable)]
FloatMatrix = Annotated[list[list[float | None]], BeforeValidator(jsonable)]
IntList = Annotated[list[int], BeforeValidator(jsonable)]
StrList = Annotated[list[str], BeforeValidator(jsonable)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class FeatureChangeOut(Out):
    feature: str
    non_finite: int
    imputed: int
    fill_value: float | None


class PreprocessingReportOut(Out):
    rows_in: int
    rows_out: int
    rows_dropped: int
    cells_imputed: int
    rows_affected_by_imputation: int
    changes: list[FeatureChangeOut]
    removed_constant_features: list[str]


class DataContext(Out):
    """What the numbers were computed from."""

    dataset_id: str
    fingerprint: str
    features: list[str]
    row_indices: IntList
    """Position in the uploaded file (0-based, header excluded) of every result row."""
    preprocessing_report: PreprocessingReportOut
    sampling: Sampling | None
    space: Literal["feature", "reduced"]
    reduction: ReductionSpec | None
    threads: int
    versions: dict[str, str]
    warnings: list[ApiWarning]


class MetricOut(Out):
    value: float | None
    status: Literal["ok", "unavailable"]
    reason: str | None
    n_used: int
    n_excluded: int
    distance: str
    estimated: bool
    sample_size: int | None
    sample_seed: int | None


class EvaluationOut(Out):
    silhouette: MetricOut
    silhouette_native: MetricOut | None
    davies_bouldin: MetricOut
    calinski_harabasz: MetricOut
    coverage_percent: float


class SummaryOut(Out):
    n_clusters: int
    noise_count: int
    noise_percent: float
    sizes: dict[int, int]


class KMeansModelOut(Out):
    type: Literal["kmeans"]
    centroids: FloatMatrix
    centroids_original: FloatMatrix | None
    """In original units; absent when clustering on a projection."""
    inertia: float
    n_iter: int
    reached_max_iter: bool
    requested_k: int


class DBSCANModelOut(Out):
    type: Literal["dbscan"]
    roles: StrList
    n_core: int
    n_border: int
    ambiguous_border: IntList


class CutOut(Out):
    n_clusters: int
    last_merge_height: float
    next_merge_height: float | None
    tied: bool


class DendrogramOut(Out):
    icoord: list[list[float]]
    dcoord: list[list[float]]
    leaf_nodes: list[int]
    leaf_sizes: list[int]
    leaf_clusters: list[int | None]
    truncated: bool


class HierarchicalModelOut(Out):
    type: Literal["hierarchical"]
    linkage_matrix: FloatMatrix
    cut: CutOut
    dendrogram: DendrogramOut


ModelOut = Annotated[
    KMeansModelOut | DBSCANModelOut | HierarchicalModelOut, Field(discriminator="type")
]


class RunOut(Out):
    algorithm: AlgorithmSpec
    labels: IntList
    summary: SummaryOut
    evaluation: EvaluationOut
    model: ModelOut
    fit_ms: float
    warnings: list[ApiWarning]


class ClusterRunResult(Out):
    kind: Literal["cluster_run"]
    context: DataContext
    run: RunOut


class AgreementOut(Out):
    ari: float | None
    nmi: float | None
    n_used: int
    n_excluded: int


class PairOut(Out):
    first: int
    second: int
    agreement: AgreementOut


class ComparisonResult(Out):
    kind: Literal["comparison"]
    context: DataContext
    runs: list[RunOut]
    common_rows: int
    common_evaluations: list[EvaluationOut]
    pairs: list[PairOut]
    reference_column: str | None
    external: list[AgreementOut] | None
    colour_maps: list[dict[int, int]]
    warnings: list[ApiWarning]


class KPointOut(Out):
    k: int
    inertia: float
    silhouette: MetricOut
    n_iter: int
    n_clusters: int


class KSelectionResult(Out):
    kind: Literal["k_selection"]
    context: DataContext
    points: list[KPointOut]
    elbow_k: int | None
    warnings: list[ApiWarning]


class KDistanceResult(Out):
    kind: Literal["k_distance"]
    context: DataContext
    distances: FloatList
    k: int
    metric: str


class PCAOut(Out):
    explained_variance: FloatList
    explained_variance_ratio: FloatList
    cumulative_ratio: FloatList
    retained_ratio: float
    components: FloatMatrix
    loadings: FloatMatrix


class TSNEOut(Out):
    kl_divergence: float | None
    iterations: int
    learning_rate: float


class ReductionOut(Out):
    kind: Literal["reduction"]
    context: DataContext
    method: Literal["pca", "tsne", "umap"]
    coordinates: FloatMatrix
    params: dict[str, Any]
    caveat: str
    pca: PCAOut | None
    tsne: TSNEOut | None
    fit_ms: float
    warnings: list[ApiWarning]


class PointsResult(Out):
    kind: Literal["points"]
    context: DataContext
    axis_labels: list[str]
    coordinates: FloatMatrix
    overlay: FloatMatrix | None
    explained_variance_ratio: FloatList | None
    """Of the shown components; only for the PCA view."""
    caveat: str | None


class RelocationOut(Out):
    cluster: int
    row: int


class KMeansFrameOut(Out):
    phase: Literal["initial", "assign", "update", "final_assign"]
    iteration: int
    centroids: FloatMatrix
    labels: Annotated[list[int] | None, BeforeValidator(jsonable)]
    squared_distances: Annotated[list[list[float]] | None, BeforeValidator(jsonable)]
    inertia: float | None
    shift: float | None
    relocated: list[RelocationOut]


class ParityOut(Out):
    matches: bool
    max_centroid_difference: float
    label_mismatches: int
    reference_iterations: int


class TraceProjectionOut(Out):
    points: FloatMatrix
    centroids: list[FloatMatrix]
    explained_variance_ratio: Annotated[list[float] | None, BeforeValidator(jsonable)]


class KMeansTraceOut(Out):
    initial_rows: list[int] | None
    frames: list[KMeansFrameOut]
    iterations: int
    stop_reason: Literal["labels_unchanged", "shift_below_tolerance", "max_iter"]
    shift_threshold: float
    parity: ParityOut
    projection: TraceProjectionOut


class DBSCANEventOut(Out):
    type: Literal["not_core", "start_cluster", "expand"]
    row: int
    cluster: int | None
    neighbours: list[int]
    added_core: list[int]
    added_border: list[int]


class DBSCANTraceOut(Out):
    events: list[DBSCANEventOut]
    is_core: list[bool]
    labels: IntList
    matches_reference: bool


class MergeStepOut(Out):
    left: int
    right: int
    node: int
    height: float
    members: list[int]
    labels_after: IntList
    n_clusters_after: int


class HierarchicalTraceOut(Out):
    distances: FloatMatrix
    initial_labels: IntList
    steps: list[MergeStepOut]
    dendrogram: DendrogramOut
    formula: str


class KMeansTraceResult(Out):
    kind: Literal["kmeans_trace"]
    context: DataContext
    points: FloatMatrix
    """Preprocessed rows the trace ran on."""
    trace: KMeansTraceOut


class DBSCANTraceResult(Out):
    kind: Literal["dbscan_trace"]
    context: DataContext
    points: FloatMatrix
    trace: DBSCANTraceOut


class HierarchicalTraceResult(Out):
    kind: Literal["hierarchical_trace"]
    context: DataContext
    points: FloatMatrix
    trace: HierarchicalTraceOut


JobResult = Annotated[
    ClusterRunResult
    | ComparisonResult
    | KSelectionResult
    | KDistanceResult
    | ReductionOut
    | PointsResult
    | KMeansTraceResult
    | DBSCANTraceResult
    | HierarchicalTraceResult,
    Field(discriminator="kind"),
]
