import itertools

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sklearn.datasets import make_blobs, make_moons
from sklearn.metrics import adjusted_rand_score

from app.ml.clustering.dbscan import DBSCANParams
from app.ml.clustering.hierarchical import HierarchicalParams, run_hierarchical
from app.ml.common import MLError
from app.ml.simulation.dbscan_trace import trace_dbscan
from app.ml.simulation.hierarchical_trace import trace_hierarchical
from app.ml.simulation.kmeans_trace import KMeansTraceParams, trace_kmeans
from tests.unit.helpers import LIMITS


@settings(max_examples=60, deadline=None)
@given(
    seed=st.integers(0, 10_000),
    k=st.integers(1, 6),
    init=st.sampled_from(["k-means++", "random"]),
    max_iter=st.sampled_from([1, 3, 100]),
    tol=st.sampled_from([0.0, 1e-4, 0.5]),
)
def test_kmeans_trace_matches_scikit_learn(
    seed: int, k: int, init: str, max_iter: int, tol: float
) -> None:
    X = np.random.default_rng(seed).normal(size=(50, 3))
    params = KMeansTraceParams(k=k, init=init, max_iter=max_iter, tol=tol, random_state=seed)
    trace = trace_kmeans(X, params, LIMITS)

    assert trace.parity.matches, trace.parity
    assert trace.iterations == trace.parity.reference_iterations
    # Without relocation, neither half-step of Lloyd can increase the objective.
    if not any(f.relocated for f in trace.frames):
        history = [f.inertia for f in trace.frames if f.inertia is not None]
        assert all(b <= a + 1e-9 for a, b in itertools.pairwise(history))


def test_kmeans_frames_show_real_arithmetic() -> None:
    X = np.array([[0.0], [1.0], [10.0], [11.0]])
    trace = trace_kmeans(X, KMeansTraceParams(k=2, initial_centroids=((0.0,), (1.0,))), LIMITS)
    initial, assign, update = trace.frames[:3]

    assert initial.labels is None
    assert assign.labels is not None and assign.labels.tolist() == [0, 1, 1, 1]
    assert assign.squared_distances is not None
    assert assign.squared_distances[2].tolist() == [100.0, 81.0]
    np.testing.assert_allclose(update.centroids, [[0.0], [22 / 3]])
    assert trace.frames[-1].centroids.tolist() == [[0.5], [10.5]]
    assert trace.stop_reason in ("labels_unchanged", "shift_below_tolerance")
    assert trace.projection.points.shape == (4, 2)
    assert trace.projection.explained_variance_ratio is None


def test_kmeans_empty_cluster_relocation_matches_scikit_learn() -> None:
    X, _ = make_blobs(n_samples=40, centers=2, random_state=1)
    far = ((float(X[0, 0]), float(X[0, 1])), (1e3, 1e3), (2e3, 2e3))
    trace = trace_kmeans(X, KMeansTraceParams(k=3, initial_centroids=far), LIMITS)

    assert any(f.relocated for f in trace.frames)
    assert trace.parity.matches, trace.parity


def test_kmeans_projection_of_centroids_for_many_features() -> None:
    X, _ = make_blobs(n_samples=60, n_features=5, centers=3, random_state=2)
    trace = trace_kmeans(X, KMeansTraceParams(k=3), LIMITS)
    final = trace.frames[-1]
    assert final.labels is not None
    means = [trace.projection.points[final.labels == j].mean(0) for j in range(3)]

    np.testing.assert_allclose(trace.projection.centroids[-1], means, atol=1e-6)
    assert trace.projection.explained_variance_ratio is not None


def test_kmeans_trace_rejects_bad_input() -> None:
    X = np.zeros((3, 2))
    with pytest.raises(MLError):
        trace_kmeans(X, KMeansTraceParams(k=4), LIMITS)
    with pytest.raises(MLError, match="Provide 2 centroids"):
        trace_kmeans(X, KMeansTraceParams(k=2, initial_centroids=((0.0, 0.0),)), LIMITS)
    with pytest.raises(MLError, match="limited to"):
        trace_kmeans(np.zeros((2001, 1)), KMeansTraceParams(k=2), LIMITS)


@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 10_000), eps=st.floats(0.1, 2.0), min_samples=st.integers(1, 8))
def test_dbscan_trace_matches_scikit_learn(seed: int, eps: float, min_samples: int) -> None:
    X = np.random.default_rng(seed).normal(size=(60, 2))
    trace = trace_dbscan(X, DBSCANParams(eps=eps, min_samples=min_samples), LIMITS)

    assert trace.matches_reference


def test_dbscan_events_rebuild_the_labels() -> None:
    X, _ = make_moons(n_samples=100, noise=0.08, random_state=1)
    trace = trace_dbscan(X, DBSCANParams(eps=0.2, min_samples=5), LIMITS)
    labels = np.full(100, -1)
    for event in trace.events:
        if event.type == "start_cluster":
            labels[event.row] = event.cluster
        if event.type == "expand":
            assert trace.is_core[event.row]
            labels[event.added_core + event.added_border] = event.cluster

    np.testing.assert_array_equal(labels, trace.labels)


@pytest.mark.parametrize("linkage", ["single", "complete", "average", "ward"])
def test_hierarchical_heights_follow_the_linkage_definition(linkage: str) -> None:
    X = np.random.default_rng(3).normal(size=(15, 3))
    trace = trace_hierarchical(X, HierarchicalParams(n_clusters=3, linkage=linkage), LIMITS)
    before = {i: [i] for i in range(15)}
    for step in trace.steps:
        a, b = before.pop(step.left), before.pop(step.right)
        block = np.linalg.norm(X[a][:, None] - X[b][None], axis=2)
        gap = np.linalg.norm(X[a].mean(0) - X[b].mean(0))
        expected = {
            "single": block.min(),
            "complete": block.max(),
            "average": block.mean(),
            "ward": np.sqrt(2 * len(a) * len(b) / (len(a) + len(b))) * gap,
        }[linkage]
        assert step.height == pytest.approx(expected)
        before[step.node] = step.members

    at_three = next(s for s in trace.steps if s.n_clusters_after == 3)
    fitted = run_hierarchical(X, HierarchicalParams(n_clusters=3, linkage=linkage), LIMITS)
    assert adjusted_rand_score(fitted.labels, at_three.labels_after) == pytest.approx(1.0)
    assert len(trace.steps) == 14 and trace.distances.shape == (15, 15)


def test_hierarchical_simulator_limit() -> None:
    with pytest.raises(MLError, match="limited to"):
        trace_hierarchical(np.zeros((61, 1)), HierarchicalParams(n_clusters=2), LIMITS)
