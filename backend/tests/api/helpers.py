import time
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient


def new_user(app: FastAPI) -> TestClient:
    """A client with its own session cookie. The application must already be running."""
    client = TestClient(app, raise_server_exceptions=False)
    assert client.post("/api/session").status_code == 200
    return client


def upload(client: TestClient, content: bytes, name: str = "data.csv", **options: object) -> Any:
    import json

    return client.post(
        "/api/datasets/upload",
        files={"file": (name, content, "text/csv")},
        data={"options": json.dumps(options)},
    )


def sample(client: TestClient, name: str = "blobs") -> str:
    response = client.post(f"/api/datasets/samples/{name}")
    assert response.status_code == 201, response.text
    return str(response.json()["data"]["id"])


def pipeline(dataset_id: str, features: tuple[str, ...] = ("x", "y"), **extra: object) -> dict:
    return {
        "dataset_id": dataset_id,
        "preprocessing": {"features": list(features), "scaler": "standard"},
        **extra,
    }


def wait(client: TestClient, job_id: str, timeout: float = 150) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()["data"]
        if job["state"] not in ("queued", "running"):
            return dict(job)
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def run_job(client: TestClient, path: str, body: dict) -> dict:
    response = client.post(path, json=body)
    assert response.status_code == 202, response.text
    return wait(client, response.json()["data"]["job_id"])


def succeed(client: TestClient, path: str, body: dict) -> dict:
    job = run_job(client, path, body)
    assert job["state"] == "succeeded", job["error"]
    return dict(job["result"])
