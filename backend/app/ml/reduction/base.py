"""The result shape shared by the projection methods. Coordinates are for display."""

from dataclasses import dataclass
from typing import Any, Literal

from app.ml.common import FloatArray, MLError, Notice

Method = Literal["pca", "tsne", "umap"]


@dataclass(frozen=True)
class ReductionResult[DetailT]:
    method: Method
    coordinates: FloatArray
    params: dict[str, Any]
    """Effective settings, including ones fixed by ClusterVerse."""
    caveat: str
    """Must be displayed with the plot."""
    details: DetailT
    fit_ms: float
    warnings: list[Notice]


def require_dimensions(n_components: int, n_features: int) -> None:
    if n_features < n_components:
        raise MLError(
            "TOO_FEW_FEATURES",
            f"A {n_components}D view needs at least {n_components} features; "
            f"there are {n_features}.",
            "n_components",
        )
