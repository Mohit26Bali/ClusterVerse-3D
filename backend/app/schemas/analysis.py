"""Requests for computations. The ML configuration models are reused as they are."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.ml.clustering.dbscan import DBSCANParams
from app.ml.clustering.hierarchical import HierarchicalParams
from app.ml.clustering.kmeans import KMeansParams
from app.ml.common import StrictModel
from app.ml.comparison import AlgorithmSpec
from app.ml.evaluation.metrics import Distance
from app.ml.preprocessing.pipeline import PreprocessingConfig
from app.ml.reduction.spec import ReductionSpec
from app.ml.simulation.kmeans_trace import KMeansTraceParams

DatasetId = Annotated[str, Field(pattern=r"^ds_[0-9a-f]{32}$")]


class Sampling(StrictModel):
    """Rows are sampled only when the user asks."""

    size: int = Field(ge=2)
    seed: int = Field(default=0, ge=0, le=2**32 - 1)


class FeatureSpace(StrictModel):
    type: Literal["feature"] = "feature"


class ReducedSpace(StrictModel):
    """Clustering on projected coordinates is a different problem and needs consent."""

    type: Literal["reduced"]
    reduction: ReductionSpec
    acknowledged_warning: Literal[True]


Space = Annotated[FeatureSpace | ReducedSpace, Field(discriminator="type")]


class DataRequest(StrictModel):
    dataset_id: DatasetId
    preprocessing: PreprocessingConfig
    sampling: Sampling | None = None


class ClusterRequest(DataRequest):
    algorithm: AlgorithmSpec
    space: Space = FeatureSpace()


class CompareRequest(DataRequest):
    algorithms: tuple[AlgorithmSpec, ...] = Field(min_length=1, max_length=6)
    space: Space = FeatureSpace()
    reference_column: str | None = None
    """A held-out label column, to report agreement with it."""

    @model_validator(mode="after")
    def reference_is_held_out(self) -> "CompareRequest":
        if self.reference_column in self.preprocessing.features:
            raise ValueError("The reference column must not also be a feature")
        return self


class KSelectionRequest(DataRequest):
    k_min: int = Field(default=1, ge=1, le=30)
    k_max: int = Field(default=10, ge=1, le=30)
    init: Literal["k-means++", "random"] = "k-means++"
    n_init: int = Field(default=10, ge=1, le=50)
    random_state: int = Field(default=42, ge=0, le=2**32 - 1)

    @model_validator(mode="after")
    def ordered_range(self) -> "KSelectionRequest":
        if self.k_max < self.k_min:
            raise ValueError("k_max must not be below k_min")
        return self

    def base_params(self) -> KMeansParams:
        return KMeansParams(
            k=self.k_min, init=self.init, n_init=self.n_init, random_state=self.random_state
        )


class KDistanceRequest(DataRequest):
    min_samples: int = Field(ge=1)
    metric: Distance = "euclidean"


class ReduceRequest(DataRequest):
    reduction: ReductionSpec


class FeatureView(StrictModel):
    type: Literal["features"]
    axes: tuple[str, ...] = Field(min_length=2, max_length=3)


class PCAView(StrictModel):
    type: Literal["pca"]
    n_components: Literal[2, 3] = 2


class PointsRequest(DataRequest):
    """Coordinates for plotting a result, from the same preprocessed matrix it used."""

    view: Annotated[FeatureView | PCAView, Field(discriminator="type")]
    overlay: tuple[tuple[float, ...], ...] | None = Field(default=None, max_length=1000)
    """Extra points in the preprocessed space, such as centroids, to place in the same view."""


class KMeansTraceRequest(DataRequest):
    params: KMeansTraceParams


class DBSCANTraceRequest(DataRequest):
    params: DBSCANParams


class HierarchicalTraceRequest(DataRequest):
    params: HierarchicalParams


class PreprocessingPreviewRequest(DataRequest):
    pass
