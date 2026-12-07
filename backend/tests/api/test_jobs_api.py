"""Cancellation, timeouts and crashes, with real worker processes."""

import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import create_app
from tests.api.helpers import new_user, pipeline, sample, succeed, upload, wait
from tests.conftest import make_settings

KMEANS = {"name": "kmeans", "params": {"k": 2}}


@pytest.fixture
def server(tmp_path: Path) -> Iterator[FastAPI]:
    app = create_app(make_settings(tmp_path, max_active_jobs_per_session=2))
    with TestClient(app):
        yield app


def slow_job(client: TestClient) -> str:
    """t-SNE on a few thousand rows: far longer than any of these tests waits."""
    rows = "".join(f"{i % 97},{i % 89},{i % 83}\n" for i in range(5000))
    dataset_id = upload(client, f"a,b,c\n{rows}".encode()).json()["data"]["id"]
    body = pipeline(
        dataset_id, ("a", "b", "c"), reduction={"name": "tsne", "params": {"max_iter": 5000}}
    )
    response = client.post("/api/visualization/reduce", json=body)
    assert response.status_code == 202, response.text
    return str(response.json()["data"]["job_id"])


def until_running(client: TestClient, job_id: str) -> None:
    deadline = time.monotonic() + 60
    while client.get(f"/api/jobs/{job_id}").json()["data"]["state"] == "queued":
        assert time.monotonic() < deadline
        time.sleep(0.05)


def quick(client: TestClient) -> None:
    result = succeed(client, "/api/clustering/run", pipeline(sample(client), algorithm=KMEANS))
    assert result["run"]["summary"]["n_clusters"] == 2


def test_cancelling_a_running_job_frees_the_worker(server: FastAPI) -> None:
    user = new_user(server)
    job_id = slow_job(user)
    until_running(user, job_id)

    cancelled = user.delete(f"/api/jobs/{job_id}").json()["data"]

    assert cancelled["state"] == "cancelled" and cancelled["result"] is None
    quick(user)


def test_jobs_time_out(server: FastAPI) -> None:
    user = new_user(server)
    job_id = slow_job(user)
    until_running(user, job_id)
    server.state.services.jobs.timeout = 0.5

    job = wait(user, job_id)

    assert (job["state"], job["error"]["code"]) == ("timed_out", "TIMEOUT")
    server.state.services.jobs.timeout = 300
    quick(user)


def test_a_crashed_worker_is_reported_and_replaced(server: FastAPI) -> None:
    user = new_user(server)
    job_id = slow_job(user)
    until_running(user, job_id)
    server.state.services.jobs._workers[0].process.kill()

    job = wait(user, job_id)

    assert (job["state"], job["error"]["code"]) == ("failed", "WORKER_CRASHED")
    quick(user)


def test_queued_jobs_are_limited_and_can_be_cancelled(server: FastAPI) -> None:
    user = new_user(server)
    first = slow_job(user)
    second = slow_job(user)
    dataset_id = sample(user)

    third = user.post("/api/clustering/run", json=pipeline(dataset_id, algorithm=KMEANS))

    assert (third.status_code, third.json()["error"]["code"]) == (429, "TOO_MANY_JOBS")
    assert user.get(f"/api/jobs/{second}").json()["data"]["state"] == "queued"
    assert user.delete(f"/api/jobs/{second}").json()["data"]["state"] == "cancelled"
    user.delete(f"/api/jobs/{first}")
