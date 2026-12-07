from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from tests.api.helpers import new_user, pipeline, run_job, sample
from tests.conftest import make_settings

KMEANS = {"name": "kmeans", "params": {"k": 3}}
FEATURES = {"type": "features", "axes": ["x", "y"]}


def test_plot_jobs_do_not_push_out_results(tmp_path: Path) -> None:
    app = create_app(make_settings(tmp_path, max_finished_jobs_per_session=2))
    with TestClient(app):
        user = new_user(app)
        dataset_id = sample(user)
        run = run_job(user, "/api/clustering/run", pipeline(dataset_id, algorithm=KMEANS))
        for _ in range(3):
            run_job(user, "/api/visualization/points", pipeline(dataset_id, view=FEATURES))

        assert user.get(f"/api/jobs/{run['id']}").status_code == 200


def test_identical_deterministic_work_is_reused_within_a_session_only(tmp_path: Path) -> None:
    app = create_app(make_settings(tmp_path))
    with TestClient(app):
        user, other = new_user(app), new_user(app)
        dataset_id = sample(user)
        body = pipeline(dataset_id, reduction={"name": "pca", "params": {"n_components": 2}})

        first = run_job(user, "/api/visualization/reduce", body)
        again = user.post("/api/visualization/reduce", json=body).json()["data"]
        reused = user.get(f"/api/jobs/{again['job_id']}").json()["data"]
        changed = pipeline(dataset_id, reduction={"name": "pca", "params": {"n_components": 1}})
        different = user.post("/api/visualization/reduce", json=changed).json()["data"]

        assert again["state"] == "succeeded" and again["job_id"] != first["id"]
        assert reused["result"]["coordinates"] == first["result"]["coordinates"]
        assert "RESULT_REUSED" in {w["code"] for w in reused["result"]["warnings"]}
        assert "RESULT_REUSED" not in {w["code"] for w in first["result"]["warnings"]}
        assert different["state"] != "succeeded"
        assert other.get(f"/api/jobs/{again['job_id']}").status_code == 404


def test_clustering_is_always_measured_afresh(tmp_path: Path) -> None:
    app = create_app(make_settings(tmp_path))
    with TestClient(app):
        user = new_user(app)
        body = pipeline(sample(user), algorithm=KMEANS)
        run_job(user, "/api/clustering/run", body)

        again = user.post("/api/clustering/run", json=body).json()["data"]

        assert again["state"] != "succeeded"


def test_results_held_in_memory_are_bounded_across_sessions(tmp_path: Path) -> None:
    app = create_app(make_settings(tmp_path, max_finished_jobs_total=2))
    with TestClient(app):
        first = new_user(app)
        oldest = run_job(first, "/api/clustering/run", pipeline(sample(first), algorithm=KMEANS))
        second = new_user(app)
        for _ in range(2):
            run_job(second, "/api/clustering/run", pipeline(sample(second), algorithm=KMEANS))

        assert first.get(f"/api/jobs/{oldest['id']}").status_code == 404
