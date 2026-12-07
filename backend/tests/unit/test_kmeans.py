import numpy as np
import pytest
from sklearn.cluster import KMeans
from sklearn.datasets import make_blobs
from sklearn.metrics import adjusted_rand_score

from app.core.config import Limits
from app.ml.clustering.kmeans import KMeansParams, explore_k, find_elbow, run_kmeans
from app.ml.common import MLError
from tests.unit.helpers import LIMITS, codes

X, TRUTH = make_blobs(n_samples=150, n_features=3, centers=3, cluster_std=0.6, random_state=3)


def params(**kwargs: object) -> KMeansParams:
    return KMeansParams.model_validate({"k": 3} | kwargs)


def test_recovers_separated_blobs_and_inertia_matches_definition() -> None:
    result = run_kmeans(X, params(), LIMITS)
    manual = sum(
        ((X[result.labels == j] - c) ** 2).sum() for j, c in enumerate(result.model.centroids)
    )

    assert result.summary.n_clusters == 3
    assert adjusted_rand_score(TRUTH, result.labels) == pytest.approx(1.0)
    assert result.model.inertia == pytest.approx(manual)
    assert not result.model.reached_max_iter
    assert result.fit_ms > 0


def test_matches_scikit_learn() -> None:
    result = run_kmeans(X, params(random_state=5), LIMITS)
    reference = KMeans(3, n_init=10, random_state=5, algorithm="lloyd").fit(X)

    np.testing.assert_array_equal(result.labels, reference.labels_)
    np.testing.assert_allclose(result.model.centroids, reference.cluster_centers_)


@pytest.mark.parametrize("seed", [0, 1, 99])
def test_fixed_seed_repeats(seed: int) -> None:
    first = run_kmeans(X, params(random_state=seed, init="random", n_init=1), LIMITS)
    second = run_kmeans(X, params(random_state=seed, init="random", n_init=1), LIMITS)

    np.testing.assert_array_equal(first.labels, second.labels)


@pytest.mark.parametrize("bad", [{"k": 0}, {"k": -2}, {"n_init": 0}, {"tol": -1}, {"init": "x"}])
def test_invalid_parameters(bad: dict) -> None:
    with pytest.raises(ValueError):
        params(**bad)


def test_k_cannot_exceed_rows_and_row_limit_applies() -> None:
    with pytest.raises(MLError, match="must not exceed"):
        run_kmeans(X[:2], params(), LIMITS)
    with pytest.raises(MLError, match="limited to"):
        run_kmeans(X, params(), Limits(max_rows_kmeans=10))


def test_k_equal_one_has_no_internal_metrics() -> None:
    result = run_kmeans(X, params(k=1), LIMITS)

    assert result.summary.n_clusters == 1
    assert result.model.inertia == pytest.approx(((X - X.mean(0)) ** 2).sum())
    assert result.evaluation.silhouette.reason == "single_cluster"


@pytest.mark.parametrize("data", [np.array([[0.0, 0], [0, 0], [5, 5], [5, 5]]), np.ones((6, 2))])
def test_duplicate_and_identical_rows(data: np.ndarray) -> None:
    result = run_kmeans(data, params(), LIMITS)

    assert result.summary.n_clusters == np.unique(data, axis=0).shape[0]
    assert {"TOO_FEW_DISTINCT_ROWS", "EMPTY_CLUSTERS"} <= codes(result.warnings)
    assert result.model.inertia == pytest.approx(0.0)


def test_constant_feature_does_not_change_the_partition() -> None:
    widened = np.column_stack([X, np.full(len(X), 4.0)])

    assert adjusted_rand_score(
        run_kmeans(X, params(), LIMITS).labels, run_kmeans(widened, params(), LIMITS).labels
    ) == pytest.approx(1.0)


def test_iteration_limit_is_reported() -> None:
    noise = np.random.default_rng(0).uniform(size=(500, 2))
    result = run_kmeans(noise, params(k=8, max_iter=1, n_init=1, init="random"), LIMITS)

    assert result.model.reached_max_iter
    assert "MAX_ITER_REACHED" in codes(result.warnings)


def test_k_exploration() -> None:
    selection = explore_k(X, range(1, 8), params(), LIMITS)

    assert [p.k for p in selection.points] == list(range(1, 8))
    assert selection.points[0].silhouette.reason == "single_cluster"
    assert selection.elbow_k == 3
    best = max(selection.points[1:], key=lambda p: p.silhouette.value or -1)
    assert best.k == 3


@pytest.mark.parametrize(
    ("inertias", "expected"),
    [([100, 80, 60, 40, 20], None), ([100, 20, 15, 12, 10], 2), ([5, 5, 5], None), ([9, 1], None)],
)
def test_elbow_heuristic_can_decline(inertias: list[float], expected: int | None) -> None:
    assert find_elbow(range(1, len(inertias) + 1), inertias) == expected
