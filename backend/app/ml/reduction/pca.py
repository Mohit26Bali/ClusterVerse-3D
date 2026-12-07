"""Principal component analysis of the preprocessed data (centred, not rescaled)."""

import time
from dataclasses import dataclass

import numpy as np
from pydantic import Field
from sklearn.decomposition import PCA

from app.ml.common import FloatArray, MLError, Notice, StrictModel, require_matrix
from app.ml.reduction.base import ReductionResult, require_dimensions

CAVEAT = (
    "A linear projection onto the directions of greatest variance. Variance outside the shown "
    "components is lost, so points that look close may be far apart."
)
NEGLIGIBLE_VARIANCE_RATIO = 1e-12


class PCAParams(StrictModel):
    n_components: int = Field(default=2, ge=1)


@dataclass(frozen=True)
class PCADetails:
    explained_variance: FloatArray
    """Eigenvalues of the sample covariance, for every component."""
    explained_variance_ratio: FloatArray
    cumulative_ratio: FloatArray
    retained_ratio: float
    """Share of total variance kept by the shown components."""
    components: FloatArray
    """Eigenvectors (rows), one per shown component. Their signs are arbitrary."""
    loadings: FloatArray
    """Eigenvectors scaled by the square root of their eigenvalue."""
    mean: FloatArray

    def project(self, points: FloatArray) -> FloatArray:
        """Place other points, such as centroids, in the same projection."""
        return np.asarray((points - self.mean) @ self.components.T, dtype=np.float64)


def run_pca(X: FloatArray, params: PCAParams) -> ReductionResult[PCADetails]:
    require_matrix(X, min_rows=2)
    d = params.n_components
    require_dimensions(d, X.shape[1])
    if d > X.shape[0]:
        raise MLError("TOO_FEW_ROWS", f"{d} components need at least {d} rows.", "n_components")
    if np.all(np.ptp(X, axis=0) == 0):
        raise MLError(
            "ZERO_VARIANCE", "All rows are identical, so there is no variance to project."
        )

    estimator = PCA(svd_solver="full")
    started = time.perf_counter()
    scores = estimator.fit_transform(X)
    elapsed = (time.perf_counter() - started) * 1000

    variance = np.asarray(estimator.explained_variance_, dtype=np.float64)
    ratio = np.asarray(estimator.explained_variance_ratio_, dtype=np.float64)
    components = np.asarray(estimator.components_[:d], dtype=np.float64)
    notices = []
    empty = int((ratio[:d] <= NEGLIGIBLE_VARIANCE_RATIO).sum())
    if empty:
        notices.append(
            Notice(
                "EMPTY_COMPONENTS",
                f"{empty} shown component(s) carry no variance; the data has lower rank.",
            )
        )
    return ReductionResult(
        method="pca",
        coordinates=np.asarray(scores[:, :d], dtype=np.float64),
        params={"n_components": d, "svd_solver": "full"},
        caveat=CAVEAT,
        details=PCADetails(
            explained_variance=variance,
            explained_variance_ratio=ratio,
            cumulative_ratio=np.cumsum(ratio),
            retained_ratio=float(min(ratio[:d].sum(), 1.0)),
            components=components,
            loadings=components * np.sqrt(variance[:d])[:, None],
            mean=np.asarray(estimator.mean_, dtype=np.float64),
        ),
        fit_ms=elapsed,
        warnings=notices,
    )
