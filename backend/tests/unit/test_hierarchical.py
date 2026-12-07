import numpy as np
import pytest
from scipy.cluster.hierarchy import fcluster, is_valid_linkage, linkage
from sklearn.datasets import make_blobs
from sklearn.metrics import adjusted_rand_score

from app.core.config import Limits
from app.ml.clustering.hierarchical import HierarchicalParams, run_hierarchical
from app.ml.common import MLError
from tests.unit.helpers import LIMITS, codes

X, TRUTH = make_blobs(n_samples=90, n_features=3, centers=3, cluster_std=0.5, random_state=5)
COMBINATIONS = [("ward", "euclidean")] + [
    (link, metric)
    for link in ("complete", "average", "single")
    for metric in ("euclidean", "manhattan", "cosine")
]


def params(**kwargs: object) -> HierarchicalParams:
    return HierarchicalParams.model_validate({"n_clusters": 3} | kwargs)


@pytest.mark.parametrize(("link", "metric"), COMBINATIONS)
def test_every_linkage_matches_scipy(link: str, metric: str) -> None:
    result = run_hierarchical(X, params(linkage=link, metric=metric), LIMITS)
    Z = result.model.linkage_matrix
    reference = linkage(X, method=link, metric="cityblock" if metric == "manhattan" else metric)

    assert is_valid_linkage(Z)
    assert np.all(np.diff(Z[:, 2]) >= -1e-12)
    np.testing.assert_allclose(Z[:, 2], reference[:, 2], rtol=1e-9)
    expected = fcluster(reference, 3, criterion="maxclust")
    assert adjusted_rand_score(expected, result.labels) == pytest.approx(1.0)
    assert result.summary.n_clusters == 3


def test_recovers_separated_blobs() -> None:
    result = run_hierarchical(X, params(), LIMITS)

    assert adjusted_rand_score(TRUTH, result.labels) == pytest.approx(1.0)
    cut = result.model.cut
    assert cut.next_merge_height is not None
    assert cut.last_merge_height < cut.next_merge_height and not cut.tied


@pytest.mark.parametrize("metric", ["manhattan", "cosine"])
def test_ward_rejects_other_metrics(metric: str) -> None:
    with pytest.raises(ValueError, match="Ward linkage requires"):
        params(linkage="ward", metric=metric)


def test_invalid_cluster_counts() -> None:
    with pytest.raises(ValueError):
        params(n_clusters=0)
    with pytest.raises(MLError, match="must not exceed"):
        run_hierarchical(X[:2], params(), LIMITS)
    with pytest.raises(MLError, match="At least 2"):
        run_hierarchical(X[:1], params(n_clusters=1), LIMITS)
    with pytest.raises(MLError, match="limited to"):
        run_hierarchical(X, params(), Limits(max_rows_hierarchical=10))


@pytest.mark.parametrize("n_clusters", [1, 2])
def test_two_rows(n_clusters: int) -> None:
    result = run_hierarchical(
        np.array([[0.0], [3.0]]), params(n_clusters=n_clusters, linkage="single"), LIMITS
    )

    assert result.summary.n_clusters == n_clusters
    assert result.model.linkage_matrix[0, 2] == 3.0
    assert (result.model.cut.next_merge_height is None) == (n_clusters == 1)


def test_ties_are_disclosed() -> None:
    square = np.array([[0.0, 0], [0, 1], [1, 0], [1, 1]])
    result = run_hierarchical(square, params(n_clusters=2, linkage="single"), LIMITS)

    assert result.model.cut.tied
    assert "TIED_MERGE_HEIGHTS" in codes(result.warnings)


def test_duplicate_rows() -> None:
    data = np.repeat([[0.0, 0], [4, 4]], 3, axis=0)
    result = run_hierarchical(data, params(n_clusters=2), LIMITS)

    assert sorted(result.summary.sizes.values()) == [3, 3]


def test_small_dendrogram_is_complete() -> None:
    result = run_hierarchical(X[:20], params(), LIMITS)
    drawn = result.model.dendrogram

    assert not drawn.truncated
    assert sorted(drawn.leaf_nodes) == list(range(20))
    assert drawn.leaf_clusters == [int(result.labels[i]) for i in drawn.leaf_nodes]
    assert len(drawn.icoord) == 19


def test_large_dendrogram_is_truncated_and_accounts_for_every_row() -> None:
    drawn = run_hierarchical(X, params(), LIMITS).model.dendrogram

    assert drawn.truncated and len(drawn.leaf_nodes) <= 60
    assert sum(drawn.leaf_sizes) == len(X)
    assert None not in drawn.leaf_clusters


def test_chain_shaped_tree_does_not_exhaust_recursion() -> None:
    gaps = np.cumsum(np.linspace(1, 2, 4000)).reshape(-1, 1)
    result = run_hierarchical(gaps, params(linkage="single"), LIMITS)

    assert sum(result.model.dendrogram.leaf_sizes) == 4000
