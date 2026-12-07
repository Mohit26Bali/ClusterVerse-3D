from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.api.helpers import new_user, pipeline, run_job, sample, succeed, upload

KMEANS = {"name": "kmeans", "params": {"k": 3}}
DBSCAN = {"name": "dbscan", "params": {"eps": 0.3, "min_samples": 5}}
WARD = {"name": "hierarchical", "params": {"n_clusters": 3}}


@pytest.mark.parametrize("algorithm", [KMEANS, DBSCAN, WARD], ids=lambda a: a["name"])
def test_each_algorithm_runs_end_to_end(user: TestClient, algorithm: dict) -> None:
    result = succeed(user, "/api/clustering/run", pipeline(sample(user), algorithm=algorithm))
    run, context = result["run"], result["context"]

    assert result["kind"] == "cluster_run"
    assert len(run["labels"]) == len(context["row_indices"]) == 300
    assert run["model"]["type"] == algorithm["name"]
    assert run["evaluation"]["silhouette"]["status"] == "ok"
    assert context["fingerprint"].startswith("sha256:")
    assert context["space"] == "feature" and context["versions"]["scikit-learn"]
    if algorithm is KMEANS:
        original = run["model"]["centroids_original"]
        assert len(original) == 3 and abs(original[0][0]) > 1


def test_unavailable_metrics_are_null_with_a_reason(user: TestClient) -> None:
    dataset_id = upload(user, b"x\n" + "".join(f"{i}\n" for i in range(20)).encode()).json()[
        "data"
    ]["id"]
    nothing = {"name": "dbscan", "params": {"eps": 0.01, "min_samples": 3}}

    run = succeed(user, "/api/clustering/run", pipeline(dataset_id, ("x",), algorithm=nothing))[
        "run"
    ]

    assert run["summary"] == {
        "n_clusters": 0,
        "noise_count": 20,
        "noise_percent": 100.0,
        "sizes": {},
    }
    silhouette = run["evaluation"]["silhouette"]
    assert (silhouette["value"], silhouette["reason"]) == (None, "all_noise")


def test_comparison_with_held_out_labels(user: TestClient) -> None:
    body = pipeline(sample(user), algorithms=[KMEANS, DBSCAN, WARD], reference_column="true_group")
    result = succeed(user, "/api/clustering/compare", body)

    assert [r["algorithm"]["name"] for r in result["runs"]] == ["kmeans", "dbscan", "hierarchical"]
    assert result["external"][0]["ari"] > 0.8
    assert len(result["pairs"]) == 3 and len(result["colour_maps"]) == 3


def test_sampling_is_explicit_and_reported(user: TestClient) -> None:
    body = pipeline(sample(user), algorithm=KMEANS, sampling={"size": 50, "seed": 3})
    result = succeed(user, "/api/clustering/run", body)

    assert len(result["run"]["labels"]) == 50
    assert result["context"]["sampling"] == {"size": 50, "seed": 3}
    assert "ROWS_SAMPLED" in {w["code"] for w in result["context"]["warnings"]}


def test_clustering_a_projection_needs_consent(user: TestClient) -> None:
    dataset_id = sample(user, "iris")
    features = ("sepal length (cm)", "sepal width (cm)", "petal length (cm)")
    space = {"type": "reduced", "reduction": {"name": "pca", "params": {"n_components": 2}}}

    refused = user.post(
        "/api/clustering/run", json=pipeline(dataset_id, features, algorithm=KMEANS, space=space)
    )
    assert refused.status_code == 422

    space["acknowledged_warning"] = True
    result = succeed(
        user, "/api/clustering/run", pipeline(dataset_id, features, algorithm=KMEANS, space=space)
    )
    assert result["context"]["space"] == "reduced"
    assert result["run"]["model"]["centroids_original"] is None
    assert "CLUSTERED_ON_PROJECTION" in {w["code"] for w in result["context"]["warnings"]}


@pytest.mark.parametrize(
    "body",
    [
        {"algorithm": {"name": "kmeans", "params": {"k": 0}}},
        {"algorithm": {"name": "hierarchical", "params": {"n_clusters": 2, "metric": "cosine"}}},
        {"algorithm": {"name": "magic", "params": {}}},
        {"algorithm": KMEANS, "surprise": 1},
        {"algorithms": [KMEANS], "reference_column": "x"},
    ],
)
def test_invalid_requests_fail_before_any_job(user: TestClient, body: dict) -> None:
    path = "/api/clustering/compare" if "algorithms" in body else "/api/clustering/run"

    response = user.post(path, json=pipeline(sample(user), **body))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    ("algorithm", "features", "expected"),
    [
        ({"name": "kmeans", "params": {"k": 500}}, ("x", "y"), "INVALID_PARAMETER"),
        (KMEANS, ("x", "true_group"), "NON_NUMERIC_FEATURE"),
    ],
)
def test_data_problems_fail_the_job_with_a_clear_error(
    user: TestClient, algorithm: dict, features: tuple, expected: str
) -> None:
    job = run_job(
        user, "/api/clustering/run", pipeline(sample(user), features, algorithm=algorithm)
    )

    assert job["state"] == "failed" and job["result"] is None
    assert job["error"]["code"] == expected and job["error"]["field"]


def test_k_exploration_and_k_distance(user: TestClient) -> None:
    dataset_id = sample(user)

    selection = succeed(user, "/api/clustering/k-selection", pipeline(dataset_id, k_max=6))
    curve = succeed(user, "/api/clustering/k-distance", pipeline(dataset_id, min_samples=5))

    assert [p["k"] for p in selection["points"]] == [1, 2, 3, 4, 5, 6]
    assert selection["points"][0]["silhouette"]["value"] is None
    assert curve["distances"] == sorted(curve["distances"]) and len(curve["distances"]) == 300


@pytest.mark.parametrize(
    "reduction",
    [
        {"name": "pca", "params": {"n_components": 2}},
        {"name": "tsne", "params": {"perplexity": 20, "max_iter": 500}},
        {"name": "umap", "params": {"n_neighbors": 10}},
    ],
    ids=lambda r: r["name"],
)
def test_projections(user: TestClient, reduction: dict) -> None:
    result = succeed(user, "/api/visualization/reduce", pipeline(sample(user), reduction=reduction))

    assert len(result["coordinates"]) == 300 and len(result["coordinates"][0]) == 2
    assert result["caveat"]
    assert (result["pca"] is not None) == (reduction["name"] == "pca")
    assert (result["tsne"] is not None) == (reduction["name"] == "tsne")


def test_points_for_plotting_match_the_clustering_rows(user: TestClient) -> None:
    dataset_id = sample(user)
    sampling = {"size": 60, "seed": 2}
    run = succeed(
        user, "/api/clustering/run", pipeline(dataset_id, algorithm=KMEANS, sampling=sampling)
    )
    centroids = run["run"]["model"]["centroids"]
    features = {"type": "features", "axes": ["y", "x"]}

    direct = succeed(
        user,
        "/api/visualization/points",
        pipeline(dataset_id, view=features, overlay=centroids, sampling=sampling),
    )
    projected = succeed(
        user,
        "/api/visualization/points",
        pipeline(dataset_id, view={"type": "pca"}, overlay=centroids, sampling=sampling),
    )

    assert direct["context"]["row_indices"] == run["context"]["row_indices"]
    assert direct["overlay"] == [[c[1], c[0]] for c in centroids]
    assert direct["caveat"] is None and direct["explained_variance_ratio"] is None
    assert len(projected["coordinates"]) == 60 and len(projected["overlay"]) == 3
    assert sum(projected["explained_variance_ratio"]) == pytest.approx(1.0)
    # A projected centroid is the mean of its projected members.
    labelled = zip(projected["coordinates"], run["run"]["labels"], strict=True)
    members = [point for point, group in labelled if group == 0]
    mean = [sum(axis) / len(members) for axis in zip(*members, strict=False)]
    assert projected["overlay"][0] == pytest.approx(mean, abs=1e-6)


@pytest.mark.parametrize(
    ("view", "overlay", "expected"),
    [
        ({"type": "features", "axes": ["x", "nope"]}, None, "UNKNOWN_FEATURE"),
        ({"type": "pca"}, [[1.0]], "INVALID_PARAMETER"),
        ({"type": "pca", "n_components": 3}, None, "TOO_FEW_FEATURES"),
    ],
)
def test_impossible_views_are_refused(
    user: TestClient, view: dict, overlay: list | None, expected: str
) -> None:
    job = run_job(
        user, "/api/visualization/points", pipeline(sample(user), view=view, overlay=overlay)
    )

    assert job["error"]["code"] == expected


def test_agreement_between_two_runs(server: FastAPI, user: TestClient) -> None:
    dataset_id = sample(user)
    scaled = run_job(user, "/api/clustering/run", pipeline(dataset_id, algorithm=KMEANS))
    raw_body = pipeline(dataset_id, algorithm=KMEANS)
    raw_body["preprocessing"]["scaler"] = "none"
    raw = run_job(user, "/api/clustering/run", raw_body)
    other = run_job(user, "/api/clustering/run", pipeline(sample(user, "moons"), algorithm=KMEANS))

    def ask(client: TestClient, second: str) -> Any:
        return client.post("/api/jobs/agreement", json={"first": scaled["id"], "second": second})

    result = ask(user, raw["id"]).json()["data"]
    assert result["same_rows"] and result["agreement"]["n_used"] == 300
    assert -0.5 <= result["agreement"]["ari"] <= 1
    assert ask(user, scaled["id"]).json()["data"]["agreement"]["ari"] == pytest.approx(1.0)
    assert ask(user, other["id"]).json()["error"]["code"] == "DIFFERENT_DATA"
    assert ask(new_user(server), raw["id"]).status_code == 404


def test_simulators(user: TestClient) -> None:
    dataset_id = sample(user)
    small = {"size": 40, "seed": 1}

    kmeans = succeed(user, "/api/simulations/kmeans", pipeline(dataset_id, params={"k": 3}))
    dbscan = succeed(
        user, "/api/simulations/dbscan", pipeline(dataset_id, params={"eps": 0.3, "min_samples": 5})
    )
    tree = succeed(
        user,
        "/api/simulations/hierarchical",
        pipeline(dataset_id, params={"n_clusters": 3}, sampling=small),
    )
    too_big = run_job(
        user, "/api/simulations/hierarchical", pipeline(dataset_id, params={"n_clusters": 3})
    )

    assert kmeans["trace"]["parity"]["matches"] and kmeans["trace"]["frames"][0]["labels"] is None
    assert dbscan["trace"]["matches_reference"] and len(dbscan["points"]) == 300
    assert len(tree["trace"]["steps"]) == 39
    assert too_big["error"]["code"] == "ROW_LIMIT_EXCEEDED"


def test_jobs_are_private(server: FastAPI, user: TestClient) -> None:
    job = run_job(user, "/api/clustering/run", pipeline(sample(user), algorithm=KMEANS))
    stranger = new_user(server)

    assert stranger.get(f"/api/jobs/{job['id']}").status_code == 404
    assert stranger.delete(f"/api/jobs/{job['id']}").status_code == 404
