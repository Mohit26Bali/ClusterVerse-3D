import numpy as np
import pytest
from sklearn.datasets import make_blobs
from sklearn.manifold import TSNE
from threadpoolctl import threadpool_limits

from app.core.config import Limits
from app.ml.common import MLError
from app.ml.reduction.pca import PCAParams, run_pca
from app.ml.reduction.tsne import TSNEParams, run_tsne
from app.ml.reduction.umap_embedding import UMAPParams, run_umap
from tests.unit.helpers import LIMITS, codes

X, _ = make_blobs(n_samples=80, n_features=5, centers=3, random_state=0)


def test_pca_matches_the_covariance_eigendecomposition() -> None:
    result = run_pca(X, PCAParams(n_components=3))
    centred = X - X.mean(0)
    values, vectors = np.linalg.eigh(np.cov(centred, rowvar=False))
    values, vectors = values[::-1], vectors[:, ::-1]
    details = result.details

    np.testing.assert_allclose(details.explained_variance, values)
    np.testing.assert_allclose(details.explained_variance_ratio, values / values.sum())
    np.testing.assert_allclose(np.abs(result.coordinates), np.abs(centred @ vectors[:, :3]))
    np.testing.assert_allclose(details.loadings, details.components * np.sqrt(values[:3])[:, None])
    np.testing.assert_allclose(details.project(X), result.coordinates)
    assert details.cumulative_ratio[-1] == pytest.approx(1.0)
    assert 0 < details.retained_ratio <= 1
    assert result.coordinates.shape == (80, 3)


def test_all_components_reconstruct_the_data() -> None:
    result = run_pca(X, PCAParams(n_components=5))
    rebuilt = result.coordinates @ result.details.components + result.details.mean

    np.testing.assert_allclose(rebuilt, X)


@pytest.mark.parametrize(
    ("data", "n", "code"),
    [
        (X[:, :2], 3, "TOO_FEW_FEATURES"),
        (X[:, :1], 2, "TOO_FEW_FEATURES"),
        (np.ones((10, 3)), 2, "ZERO_VARIANCE"),
        (X[:2], 3, "TOO_FEW_ROWS"),
        (X[:1], 1, "TOO_FEW_ROWS"),
    ],
)
def test_pca_constraints(data: np.ndarray, n: int, code: str) -> None:
    with pytest.raises(MLError) as raised:
        run_pca(data, PCAParams(n_components=n))

    assert raised.value.code == code


def test_pca_reports_components_without_variance() -> None:
    line = np.outer(np.arange(6.0), [1.0, 2.0, 3.0])

    assert "EMPTY_COMPONENTS" in codes(run_pca(line, PCAParams(n_components=2)).warnings)


@pytest.mark.parametrize("n_components", [2, 3])
def test_tsne_shape_and_repeatability(n_components: int) -> None:
    params = TSNEParams(n_components=n_components, perplexity=10, max_iter=500)

    with threadpool_limits(limits=1):
        first = run_tsne(X, params, LIMITS)
        second = run_tsne(X, params, LIMITS)

    assert first.coordinates.shape == (80, n_components)
    np.testing.assert_allclose(first.coordinates, second.coordinates, atol=1e-6)
    assert first.details.iterations == 500
    assert first.details.kl_divergence is not None and 0 <= first.details.kl_divergence < 100
    assert first.params["method"] == "barnes_hut"


def test_tsne_requires_iterations_after_early_exaggeration() -> None:
    """The library behaviour behind the minimum: no refinement, meaningless KL divergence."""
    broken = TSNE(perplexity=10, max_iter=250, random_state=0).fit(X)

    assert broken.kl_divergence_ == np.finfo(float).max
    with pytest.raises(ValueError):
        TSNEParams(max_iter=499)


@pytest.mark.parametrize("perplexity", [80, 200])
def test_tsne_perplexity_must_be_below_row_count(perplexity: float) -> None:
    with pytest.raises(MLError, match="Perplexity must be below"):
        run_tsne(X, TSNEParams(perplexity=perplexity), LIMITS)


def test_tsne_warns_on_large_perplexity_and_rejects_bad_input() -> None:
    result = run_tsne(X[:20], TSNEParams(perplexity=15, max_iter=500), LIMITS)

    assert "HIGH_PERPLEXITY" in codes(result.warnings)
    with pytest.raises(ValueError):
        TSNEParams(max_iter=250)
    with pytest.raises(ValueError):
        TSNEParams(perplexity=0)
    with pytest.raises(MLError, match="learning rate"):
        run_tsne(X, TSNEParams(learning_rate=-1.0), LIMITS)
    with pytest.raises(MLError, match="limited to"):
        run_tsne(X, TSNEParams(), Limits(max_rows_tsne=10))


@pytest.mark.parametrize("n_components", [2, 3])
def test_umap_shape_and_repeatability(n_components: int) -> None:
    params = UMAPParams(n_components=n_components, n_neighbors=10)

    with threadpool_limits(limits=1):
        first = run_umap(X, params, LIMITS)
        second = run_umap(X, params, LIMITS)

    assert first.coordinates.shape == (80, n_components)
    np.testing.assert_allclose(first.coordinates, second.coordinates, atol=1e-6)
    assert first.params["compatibility_layout"] is True


@pytest.mark.parametrize("n_components", [2, 3])
def test_umap_works_at_the_smallest_accepted_size(n_components: int) -> None:
    small = X[: n_components + 3]

    result = run_umap(small, UMAPParams(n_components=n_components, n_neighbors=2), LIMITS)

    assert np.isfinite(result.coordinates).all()


def test_umap_constraints() -> None:
    with pytest.raises(MLError, match="n_neighbors must be below"):
        run_umap(X[:10], UMAPParams(n_neighbors=10), LIMITS)
    with pytest.raises(MLError, match="At least 5"):
        run_umap(X[:4], UMAPParams(n_neighbors=2), LIMITS)
    with pytest.raises(MLError, match="min_dist"):
        run_umap(X, UMAPParams(min_dist=2.0), LIMITS)
    with pytest.raises(ValueError):
        UMAPParams(n_neighbors=1)
