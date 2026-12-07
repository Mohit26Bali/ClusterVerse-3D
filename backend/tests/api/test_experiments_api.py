import csv
import io

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.services.experiments import safe_cell
from tests.api.helpers import new_user, pipeline, run_job, sample

KMEANS = {"name": "kmeans", "params": {"k": 3}}
PCA = {"name": "pca", "params": {"n_components": 2}}


def saved(client: TestClient, dataset_id: str, name: str = "run", **extra: object) -> str:
    body = pipeline(dataset_id, algorithm=KMEANS, **extra)
    job = run_job(client, "/api/clustering/run", body)
    response = client.post("/api/experiments", json={"job_id": job["id"], "name": name})
    assert response.status_code == 201, response.text
    return str(response.json()["data"]["id"])


def test_save_reopen_export_and_delete(user: TestClient) -> None:
    dataset_id = sample(user)
    job = run_job(user, "/api/clustering/run", pipeline(dataset_id, algorithm=KMEANS))
    reduction = run_job(user, "/api/visualization/reduce", pipeline(dataset_id, reduction=PCA))

    created = user.post(
        "/api/experiments",
        json={"job_id": job["id"], "name": "first", "reduction_job_id": reduction["id"]},
    ).json()["data"]
    listed = user.get("/api/experiments").json()["data"]
    opened = user.get(f"/api/experiments/{created['id']}").json()["data"]

    assert listed["total"] == 1 and listed["items"][0]["runs"][0]["algorithm"] == "kmeans"
    record = opened["experiment"]
    assert record["result"] == job["result"]
    assert record["request"]["algorithm"]["params"]["random_state"] == 42
    assert record["embedding"]["method"] == "pca" and opened["dataset_id"] == dataset_id

    exported = user.get(f"/api/experiments/{created['id']}/export", params={"format": "csv"})
    rows = list(csv.reader(io.StringIO(exported.text)))
    assert rows[0] == ["row_index", "kmeans_cluster", "pca_1", "pca_2"] and len(rows) == 301
    assert "attachment" in exported.headers["content-disposition"]
    assert user.get(f"/api/experiments/{created['id']}/export").json()["name"] == "first"

    assert user.delete(f"/api/experiments/{created['id']}").status_code == 204
    assert user.get(f"/api/experiments/{created['id']}").status_code == 404


def test_results_cannot_be_supplied_by_the_client(user: TestClient) -> None:
    response = user.post(
        "/api/experiments",
        json={"job_id": "job_" + "0" * 32, "name": "made up", "result": {"silhouette": 1}},
    )

    assert response.status_code == 404


def test_only_matching_finished_jobs_can_be_saved(user: TestClient) -> None:
    dataset_id = sample(user)
    failed = run_job(
        user,
        "/api/clustering/run",
        pipeline(dataset_id, algorithm={"name": "kmeans", "params": {"k": 999}}),
    )
    selection = run_job(user, "/api/clustering/k-selection", pipeline(dataset_id, k_max=3))
    good = run_job(user, "/api/clustering/run", pipeline(dataset_id, algorithm=KMEANS))
    other = run_job(
        user, "/api/visualization/reduce", pipeline(sample(user, "moons"), reduction=PCA)
    )

    def save(**body: object) -> str:
        return str(user.post("/api/experiments", json={"name": "n"} | body).json()["error"]["code"])

    assert save(job_id=failed["id"]) == "JOB_NOT_FINISHED"
    assert save(job_id=selection["id"]) == "WRONG_JOB_KIND"
    assert save(job_id=good["id"], reduction_job_id=other["id"]) == "PROJECTION_MISMATCH"


def test_reopening_after_the_data_is_gone(user: TestClient) -> None:
    dataset_id = sample(user)
    experiment = saved(user, dataset_id)
    user.delete(f"/api/datasets/{dataset_id}")

    opened = user.get(f"/api/experiments/{experiment}").json()["data"]
    assert opened["dataset_id"] is None
    assert len(opened["experiment"]["result"]["run"]["labels"]) == 300

    again = sample(user)
    assert user.get(f"/api/experiments/{experiment}").json()["data"]["dataset_id"] == again


def test_comparison_flags_runs_that_are_not_comparable(user: TestClient) -> None:
    blobs, moons = sample(user), sample(user, "moons")
    a, b = saved(user, blobs, "a"), saved(user, blobs, "b")
    sampled = saved(user, blobs, "c", sampling={"size": 100, "seed": 0})
    elsewhere = saved(user, moons, "d")

    def compare(*ids: str) -> dict:
        response = user.post("/api/experiments/compare", json={"experiment_ids": list(ids)})
        return dict(response.json()["data"])

    same = compare(a, b)
    assert same["comparable"] and same["agreements"][0]["agreement"]["ari"] == pytest.approx(1.0)
    subset = compare(a, sampled)
    assert not subset["comparable"] and "Different rows." in subset["differences"]
    assert subset["agreements"][0]["agreement"]["n_used"] == 100
    different = compare(a, elsewhere)
    assert "Different dataset." in different["differences"] and different["agreements"] == []


def test_experiments_are_private(server: FastAPI, user: TestClient) -> None:
    experiment = saved(user, sample(user))
    stranger = new_user(server)

    statuses = [
        stranger.get(f"/api/experiments/{experiment}").status_code,
        stranger.get(f"/api/experiments/{experiment}/export").status_code,
        stranger.delete(f"/api/experiments/{experiment}").status_code,
        stranger.post(
            "/api/experiments/compare",
            json={"experiment_ids": [experiment, "ex_" + "0" * 32]},
        ).status_code,
    ]

    assert statuses == [404] * 4
    assert stranger.get("/api/experiments").json()["data"]["total"] == 0


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("=1+1", "'=1+1"),
        ("+cmd", "'+cmd"),
        ("-2+3", "'-2+3"),
        ("@x", "'@x"),
        ("plain", "plain"),
        (-3.5, -3.5),
        (-1, -1),
    ],
)
def test_spreadsheet_formulas_are_neutralised(value: object, expected: object) -> None:
    assert safe_cell(value) == expected
