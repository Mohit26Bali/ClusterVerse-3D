import numpy as np
import pytest
from pydantic import TypeAdapter
from sklearn.datasets import make_moons
from sklearn.metrics import adjusted_rand_score

from app.ml.common import MLError
from app.ml.comparison import AlgorithmSpec, compare
from app.ml.preprocessing.pipeline import PreprocessingConfig, preprocess
from tests.unit.helpers import LIMITS, codes, dataset

SPECS = TypeAdapter(list[AlgorithmSpec]).validate_python(
    [
        {"name": "kmeans", "params": {"k": 2}},
        {"name": "dbscan", "params": {"eps": 0.2, "min_samples": 5}},
        {"name": "hierarchical", "params": {"n_clusters": 2, "linkage": "single"}},
    ]
)


def test_two_moons_shows_why_internal_metrics_mislead() -> None:
    """DBSCAN recovers the true shapes, yet K-Means' wrong split has the better silhouette."""
    X, truth = make_moons(n_samples=300, noise=0.05, random_state=0)
    X = np.vstack([X, [[4.0, 4.0]]])
    truth = np.append(truth, -1)

    result = compare(X, SPECS, LIMITS, reference_labels=truth.astype(np.int64))
    kmeans, dbscan, _ = result.runs

    assert result.external is not None
    assert result.external[1].ari == pytest.approx(1.0)
    assert (result.external[0].ari or 0) < 0.5
    assert (kmeans.evaluation.silhouette.value or 0) > (dbscan.evaluation.silhouette.value or 0)
    assert result.common_rows == 300
    assert "COMMON_SUBSET_IS_SELECTIVE" in codes(result.warnings)
    assert all(e.silhouette.n_used == 300 for e in result.common_evaluations)
    assert len(result.pairs) == 3
    assert result.colour_maps[1][-1] == -1


def test_all_noise_run_leaves_the_common_view_unavailable() -> None:
    X = np.arange(20.0).reshape(-1, 1)
    specs = TypeAdapter(list[AlgorithmSpec]).validate_python(
        [
            {"name": "kmeans", "params": {"k": 2}},
            {"name": "dbscan", "params": {"eps": 0.1, "min_samples": 3}},
        ]
    )
    result = compare(X, specs, LIMITS)

    assert result.common_rows == 0
    assert result.common_evaluations[0].silhouette.reason == "all_noise"
    assert result.runs[0].evaluation.silhouette.status == "ok"
    assert result.pairs[0].agreement.ari is None


def test_needs_an_algorithm_and_rejects_unknown_fields() -> None:
    with pytest.raises(MLError):
        compare(np.zeros((3, 1)), [], LIMITS)
    with pytest.raises(ValueError):
        TypeAdapter(AlgorithmSpec).validate_python({"name": "kmeans", "params": {"k": 2, "x": 1}})


def test_pipeline_from_file_to_labels_keeps_row_alignment() -> None:
    parsed = dataset("a,b\n0,0\n0.1,0\n,5\n9,9\n9.1,9\n")
    data = preprocess(
        parsed, PreprocessingConfig(features=("a", "b"), scaler="standard", missing="drop_rows")
    )
    result = compare(data.X, SPECS[:1], LIMITS)
    labels = result.runs[0].labels

    assert data.row_indices.tolist() == [0, 1, 3, 4]
    assert adjusted_rand_score([0, 0, 1, 1], labels) == pytest.approx(1.0)
    centroids = data.to_original_units(result.runs[0].model.centroids)
    np.testing.assert_allclose(np.sort(centroids[:, 0]), [0.05, 9.05])
