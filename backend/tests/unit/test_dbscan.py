import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy.spatial.distance import cdist
from sklearn.datasets import make_blobs, make_moons
from sklearn.metrics import adjusted_rand_score

from app.core.config import Limits
from app.ml.clustering.dbscan import DBSCANParams, k_distance, run_dbscan
from app.ml.common import MLError
from tests.unit.helpers import LIMITS, codes

# One bridge point (row 3) within eps of a core point on each side.
BRIDGE = np.array([[-1.2], [-1.1], [-1.0], [0.0], [1.0], [1.1], [1.2]])


def params(**kwargs: object) -> DBSCANParams:
    return DBSCANParams.model_validate({"eps": 1.0, "min_samples": 4} | kwargs)


def test_hand_built_core_border_and_noise() -> None:
    X = np.array([[0.0], [0.5], [1.0], [1.9], [10.0]])
    result = run_dbscan(X, params(eps=1.0, min_samples=3), LIMITS)

    assert result.model.roles.tolist() == ["core", "core", "core", "border", "noise"]
    assert result.labels.tolist() == [0, 0, 0, 0, -1]
    assert (result.model.n_core, result.model.n_border, result.summary.noise_count) == (3, 1, 1)


def test_eps_boundary_is_inclusive_and_self_counts() -> None:
    result = run_dbscan(np.array([[0.0], [1.0]]), params(eps=1.0, min_samples=2), LIMITS)

    assert result.model.n_core == 2


def test_ambiguous_border_point_is_flagged_and_depends_on_order() -> None:
    forward = run_dbscan(BRIDGE, params(), LIMITS)
    backward = run_dbscan(BRIDGE[::-1].copy(), params(), LIMITS)

    assert forward.model.ambiguous_border.tolist() == [3]
    assert "AMBIGUOUS_BORDER_POINTS" in codes(forward.warnings)
    assert forward.labels[3] == forward.labels[0]
    assert backward.labels[::-1][3] == backward.labels[::-1][6]


@pytest.mark.parametrize(
    ("X", "truth", "eps"),
    [
        (*make_blobs(n_samples=200, centers=3, cluster_std=0.4, random_state=2), 0.8),
        (*make_moons(n_samples=300, noise=0.04, random_state=0), 0.2),
    ],
    ids=["blobs", "moons"],
)
def test_known_shapes(X: np.ndarray, truth: np.ndarray, eps: float) -> None:
    result = run_dbscan(X, params(eps=eps, min_samples=5), LIMITS)
    covered = result.labels >= 0

    assert result.summary.n_clusters == np.unique(truth).size
    assert adjusted_rand_score(truth[covered], result.labels[covered]) == pytest.approx(1.0)
    assert result.summary.noise_percent < 5


def test_all_noise_is_a_valid_result() -> None:
    result = run_dbscan(np.arange(10.0).reshape(-1, 1), params(eps=0.1, min_samples=3), LIMITS)

    assert result.summary.n_clusters == 0 and result.summary.noise_percent == 100
    assert result.evaluation.silhouette.reason == "all_noise"
    assert "NO_CLUSTERS" in codes(result.warnings)


def test_single_cluster() -> None:
    result = run_dbscan(np.arange(10.0).reshape(-1, 1), params(eps=1.0, min_samples=2), LIMITS)

    assert result.summary.n_clusters == 1
    assert result.evaluation.davies_bouldin.reason == "single_cluster"
    assert "LOW_MIN_SAMPLES" in codes(result.warnings)


@pytest.mark.parametrize(
    "bad",
    [{"eps": 0}, {"eps": -1}, {"eps": float("inf")}, {"min_samples": 0}, {"metric": "chebyshev"}],
)
def test_invalid_parameters(bad: dict) -> None:
    with pytest.raises(ValueError):
        params(**bad)


def test_cosine_rejects_zero_vectors() -> None:
    with pytest.raises(MLError, match="all-zero"):
        run_dbscan(np.array([[0.0, 0], [1, 1]]), params(metric="cosine"), LIMITS)


def test_preflight_refuses_oversized_neighbourhoods() -> None:
    X = np.random.default_rng(0).normal(size=(2000, 2))
    tight = Limits(max_neighbor_pairs=100_000)

    with pytest.raises(MLError, match="neighbour pairs"):
        run_dbscan(X, params(eps=100), tight)
    run_dbscan(X, params(eps=0.01), tight)


@settings(max_examples=40, deadline=None)
@given(
    seed=st.integers(0, 10_000),
    eps=st.floats(0.1, 2.0),
    min_samples=st.integers(1, 8),
    metric=st.sampled_from(["euclidean", "manhattan"]),
)
def test_roles_follow_the_definitions(seed: int, eps: float, min_samples: int, metric: str) -> None:
    X = np.random.default_rng(seed).normal(size=(60, 2))
    result = run_dbscan(X, params(eps=eps, min_samples=min_samples, metric=metric), LIMITS)
    near = cdist(X, X, "cityblock" if metric == "manhattan" else metric) <= eps
    core = near.sum(1) >= min_samples
    reachable = (near & core).any(1)

    np.testing.assert_array_equal(result.model.roles == "core", core)
    np.testing.assert_array_equal(result.model.roles == "noise", ~reachable)
    for i, j in zip(*np.nonzero(near & core & core[:, None]), strict=True):
        assert result.labels[i] == result.labels[j]


@pytest.mark.parametrize("min_samples", [1, 4, 10])
def test_k_distance_convention(min_samples: int) -> None:
    X = np.random.default_rng(4).normal(size=(80, 3))
    curve = k_distance(X, min_samples, "euclidean", LIMITS)
    reference = np.sort(np.sort(cdist(X, X), axis=1)[:, min_samples - 1])
    eps = float((curve.distances[30] + curve.distances[31]) / 2) or 0.5

    np.testing.assert_allclose(curve.distances, reference, atol=1e-7)
    core = run_dbscan(X, params(eps=eps, min_samples=min_samples), LIMITS).model.n_core
    assert core == int((curve.distances <= eps).sum())


def test_k_distance_rejects_impossible_k() -> None:
    with pytest.raises(MLError, match="between 1"):
        k_distance(np.ones((3, 1)), 4, "euclidean", LIMITS)
