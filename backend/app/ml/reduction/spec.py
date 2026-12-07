"""A projection chosen by name, with its own parameters."""

from typing import Annotated, Any, Literal

from pydantic import Field

from app.core.config import Limits
from app.ml.common import FloatArray, StrictModel
from app.ml.reduction.base import ReductionResult
from app.ml.reduction.pca import PCAParams, run_pca
from app.ml.reduction.tsne import TSNEParams, run_tsne
from app.ml.reduction.umap_embedding import UMAPParams, run_umap


class PCASpec(StrictModel):
    name: Literal["pca"]
    params: PCAParams = PCAParams()


class TSNESpec(StrictModel):
    name: Literal["tsne"]
    params: TSNEParams = TSNEParams()


class UMAPSpec(StrictModel):
    name: Literal["umap"]
    params: UMAPParams = UMAPParams()


ReductionSpec = Annotated[PCASpec | TSNESpec | UMAPSpec, Field(discriminator="name")]


def run_reduction(X: FloatArray, spec: ReductionSpec, limits: Limits) -> ReductionResult[Any]:
    if isinstance(spec, PCASpec):
        return run_pca(X, spec.params)
    if isinstance(spec, TSNESpec):
        return run_tsne(X, spec.params, limits)
    return run_umap(X, spec.params, limits)
