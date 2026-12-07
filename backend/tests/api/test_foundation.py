from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import AppError
from app.core.versions import TRACKED_PACKAGES


def test_health_reports_status_and_versions(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["status"] == "ok"
    assert body["data"]["python_version"] == "3.12.3"
    assert set(body["meta"]["versions"]) == set(TRACKED_PACKAGES)
    assert body["meta"]["request_id"] == response.headers["X-Request-ID"]


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/api/nope")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert len(response.headers.get_list("X-Request-ID")) == 1


def test_unexpected_error_hides_internals(app: FastAPI) -> None:
    @app.get("/api/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    response = TestClient(app, raise_server_exceptions=False).get("/api/boom")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret" not in response.text
    assert "Traceback" not in response.text
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_app_error_is_returned_as_written(app: FastAPI) -> None:
    @app.get("/api/expected")
    def expected() -> None:
        raise AppError("INVALID_PARAMETER", "k must not exceed 150.")

    response = TestClient(app).get("/api/expected")

    assert response.status_code == 422
    assert response.json()["error"] == {
        "code": "INVALID_PARAMETER",
        "message": "k must not exceed 150.",
        "details": [],
    }


def test_validation_error_does_not_echo_input(app: FastAPI) -> None:
    @app.get("/api/number")
    def number(value: int) -> int:
        return value

    response = TestClient(app).get("/api/number", params={"value": "private-text"})

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "query.value"
    assert "private-text" not in response.text


def test_foreign_host_header_is_rejected(client: TestClient) -> None:
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400


def test_nested_limits_can_be_overridden(monkeypatch) -> None:
    monkeypatch.setenv("CLUSTERVERSE_LIMITS__MAX_ROWS", "10")

    limits = Settings().limits

    assert limits.max_rows == 10
    assert limits.max_columns == 200
