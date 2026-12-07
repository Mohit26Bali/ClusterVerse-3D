import numpy as np
import pytest
from sklearn.datasets import make_blobs
from sklearn.metrics import calinski_harabasz_score, davies_bouldin_score, silhouette_score

from app.ml.common import MLError
from app.ml.evaluation.agreement import agreement, align_labels, summarise
from app.ml.evaluation.metrics import Evaluation, evaluate


def run(X: list | np.ndarray, labels: list | np.ndarray, **kwargs: object) -> Evaluation:
    options: dict = {"max_exact_silhouette": 10_000} | kwargs
    return evaluate(np.asarray(X, dtype=float), np.asarray(labels, dtype=np.int64), **options)


def reasons(result: Evaluation) -> tuple[str | None, str | None, str | None]:
    return (
        result.silhouette.reason,
        result.davies_bouldin.reason,
        result.calinski_harabasz.reason,
    )


def independent_metrics(X: np.ndarray, labels: np.ndarray) -> tuple[float, float, float]:
    """Straight from the definitions, without scikit-learn."""
    ids = np.unique(labels)
    D = np.linalg.norm(X[:, None] - X[None], axis=2)
    s = []
    for i in range(len(X)):
        own = (labels == labels[i]) & (np.arange(len(X)) != i)
        if not own.any():
            s.append(0.0)
            continue
        a = D[i, own].mean()
        b = min(D[i, labels == c].mean() for c in ids if c != labels[i])
        s.append((b - a) / max(a, b))
    centres = np.array([X[labels == c].mean(0) for c in ids])
    spread = [np.linalg.norm(X[labels == c] - centres[n], axis=1).mean() for n, c in enumerate(ids)]
    db = np.mean(
        [
            max(
                (spread[i] + spread[j]) / np.linalg.norm(centres[i] - centres[j])
                for j in range(len(ids))
                if j != i
            )
            for i in range(len(ids))
        ]
    )
    between = sum(
        (labels == c).sum() * ((centres[n] - X.mean(0)) ** 2).sum() for n, c in enumerate(ids)
    )
    within = sum(((X[labels == c] - centres[n]) ** 2).sum() for n, c in enumerate(ids))
    ch = (between / (len(ids) - 1)) / (within / (len(X) - len(ids)))
    return float(np.mean(s)), float(db), float(ch)


def test_hand_computed_two_clusters() -> None:
    # Points 0, 1 and 10, 11 on a line.
    result = run([[0], [1], [10], [11]], [0, 0, 1, 1])

    assert result.silhouette.value == pytest.approx((9.5 / 10.5 + 8.5 / 9.5) / 2)
    assert result.davies_bouldin.value == pytest.approx((0.5 + 0.5) / 10)
    assert result.calinski_harabasz.value == pytest.approx(100 / (1 / 2))


def test_against_independent_and_library_references() -> None:
    X, labels = make_blobs(n_samples=90, n_features=4, centers=3, cluster_std=3, random_state=1)
    result = run(X, labels)
    s, db, ch = independent_metrics(X, labels)

    assert result.silhouette.value == pytest.approx(s)
    assert result.davies_bouldin.value == pytest.approx(db)
    assert result.calinski_harabasz.value == pytest.approx(ch)
    assert result.silhouette.value == pytest.approx(silhouette_score(X, labels))
    assert result.davies_bouldin.value == pytest.approx(davies_bouldin_score(X, labels))
    assert result.calinski_harabasz.value == pytest.approx(calinski_harabasz_score(X, labels))


@pytest.mark.parametrize(
    ("X", "labels", "reason"),
    [
        ([[0], [1], [2]], [0, 0, 0], "single_cluster"),
        ([[0], [1], [2]], [-1, -1, -1], "all_noise"),
        ([[0], [1], [9]], [0, 0, -1], "single_cluster"),
        ([[0], [1], [2]], [0, 1, 2], "all_singletons"),
        ([[0], [1]], [0, 1], "too_few_points"),
        ([[3], [3], [3], [3]], [0, 0, 1, 1], "degenerate_data"),
    ],
)
def test_undefined_cases_report_a_reason(X: list, labels: list, reason: str) -> None:
    result = run(X, labels)

    assert reasons(result) == (reason, reason, reason)
    assert result.silhouette.value is None


def test_coincident_centroids_do_not_score_a_perfect_davies_bouldin() -> None:
    X = [[-1, 0], [1, 0], [0, -1], [0, 1]]
    result = run(X, [0, 0, 1, 1])

    assert davies_bouldin_score(X, [0, 0, 1, 1]) == 0.0  # the library behaviour guarded against
    assert result.davies_bouldin.reason == "coincident_centroids"
    assert result.calinski_harabasz.value == 0.0  # legitimately zero


@pytest.mark.parametrize("value", [5.0, 0.1])
def test_zero_within_dispersion_does_not_report_one(value: float) -> None:
    X = [[0.0]] * 3 + [[value]] * 3
    result = run(X, [0, 0, 0, 1, 1, 1])

    assert result.calinski_harabasz.reason == "zero_within_dispersion"
    assert result.davies_bouldin.value == 0.0  # legitimately perfect: distinct, tight groups
    assert result.silhouette.value == pytest.approx(1.0)


def test_tiny_scale_data_is_not_mistaken_for_degenerate() -> None:
    X = np.array([[0.0], [1.0], [10.0], [11.0]]) * 1e-10

    assert run(X, [0, 0, 1, 1]).davies_bouldin.value == pytest.approx(0.1)


def test_noise_is_excluded_and_coverage_reported() -> None:
    clean = run([[0], [1], [10], [11]], [0, 0, 1, 1])
    noisy = run([[0], [1], [10], [11], [500]], [0, 0, 1, 1, -1])

    assert noisy.silhouette.value == clean.silhouette.value
    assert (noisy.silhouette.n_used, noisy.silhouette.n_excluded) == (4, 1)
    assert noisy.coverage_percent == pytest.approx(80.0)


def test_large_inputs_give_a_labelled_estimate() -> None:
    X, labels = make_blobs(n_samples=300, centers=3, random_state=0)
    result = run(X, labels, max_exact_silhouette=100, seed=7)

    assert result.silhouette.estimated
    assert (result.silhouette.sample_size, result.silhouette.sample_seed) == (100, 7)
    assert not result.davies_bouldin.estimated


def test_native_silhouette_only_for_other_metrics() -> None:
    X, labels = make_blobs(n_samples=40, centers=2, random_state=0)

    assert run(X, labels).silhouette_native is None
    native = run(X, labels, distance="manhattan").silhouette_native
    assert native is not None
    assert native.value == pytest.approx(silhouette_score(X, labels, metric="manhattan"))


def test_non_finite_input_is_rejected() -> None:
    with pytest.raises(MLError, match="missing or infinite"):
        run([[0], [np.nan], [1]], [0, 1, 1])


def test_summary_never_counts_noise_as_a_cluster() -> None:
    summary = summarise(np.array([0, 0, 1, -1]))

    assert summary.n_clusters == 2
    assert summary.sizes == {0: 2, 1: 1}
    assert (summary.noise_count, summary.noise_percent) == (1, 25.0)


def test_alignment_recolours_without_changing_partitions() -> None:
    reference = np.array([0, 0, 1, 1, 2, 2])
    other = np.array([2, 2, 0, 0, 1, -1])

    assert align_labels(reference, other) == {2: 0, 0: 1, 1: 2, -1: -1}
    extra = align_labels(np.array([0, 0, 0, 0]), np.array([5, 5, 6, 7]))
    assert extra[5] == 0 and len({extra[5], extra[6], extra[7]}) == 3


def test_agreement_ignores_noise_and_reports_it() -> None:
    result = agreement(np.array([0, 0, 1, 1, -1]), np.array([1, 1, 0, 0, 0]))

    assert result.ari == pytest.approx(1.0)
    assert (result.n_used, result.n_excluded) == (4, 1)


def test_many_clusters_match_the_library_across_block_boundaries() -> None:
    rng = np.random.default_rng(0)
    X = rng.normal(size=(3000, 3))
    labels = rng.permutation(np.repeat(np.arange(1100), 3)[:3000])

    result = run(X, labels)

    assert result.davies_bouldin.value == pytest.approx(davies_bouldin_score(X, labels))
    assert result.calinski_harabasz.value == pytest.approx(calinski_harabasz_score(X, labels))


def test_alignment_stays_cheap_with_enormous_cluster_counts() -> None:
    labels = np.repeat(np.arange(20_000), 2)

    mapping = align_labels(labels, labels)

    assert len(mapping) == 20_001 and mapping[19_999] == 19_999
