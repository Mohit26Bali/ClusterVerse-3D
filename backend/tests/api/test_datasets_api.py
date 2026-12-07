import time
from collections.abc import Iterator

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Limits
from app.main import create_app
from tests.api.helpers import new_user, pipeline, sample, upload
from tests.conftest import make_settings

CSV = b"a,b,label\n1,10,x\n2,,y\n3,inf,x\n4,40,y\n"


def code(response: object) -> str:
    return str(response.json()["error"]["code"])  # type: ignore[attr-defined]


def test_session_cookie_is_protected(server: FastAPI) -> None:
    client = TestClient(server)
    assert client.get("/api/datasets").status_code == 401

    first = client.post("/api/session")
    cookie = first.headers["set-cookie"].lower()

    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie
    assert first.json()["data"]["created"] is True
    assert client.post("/api/session").json()["data"]["created"] is False
    assert client.get("/api/datasets").headers["cache-control"] == "no-store"


def test_forged_session_cookie_is_rejected(server: FastAPI) -> None:
    client = TestClient(server, cookies={"cv_session": "A" * 43})

    assert client.get("/api/datasets").status_code == 401


def test_cross_origin_writes_are_refused(user: TestClient) -> None:
    evil = user.post("/api/datasets/samples/blobs", headers={"origin": "http://evil.example"})
    own = user.post("/api/datasets/samples/blobs", headers={"origin": "http://localhost:5173"})

    assert (evil.status_code, code(evil)) == (403, "ORIGIN_NOT_ALLOWED")
    assert own.status_code == 201


def test_upload_describes_the_file(user: TestClient) -> None:
    response = upload(user, CSV)

    assert response.status_code == 201, response.text
    data = response.json()["data"]
    assert (data["n_rows"], data["n_columns"], data["delimiter"]) == (4, 3, ",")
    assert {c["name"]: c["kind"] for c in data["columns"]} == {
        "a": "numeric",
        "b": "numeric",
        "label": "text",
    }
    preview = user.get(f"/api/datasets/{data['id']}/preview", params={"limit": 3}).json()["data"]
    assert preview["rows"] == [[1.0, 10.0, "x"], [2.0, None, "y"], [3.0, "inf", "x"]]
    stats = user.get(f"/api/datasets/{data['id']}/statistics").json()["data"]
    assert stats["columns"][1]["info"]["infinite"] == 1
    assert stats["correlation"]["columns"] == ["a", "b"]


def test_filename_is_only_a_label(server: FastAPI, user: TestClient) -> None:
    data = upload(user, b"a\n1\n", "..\\..//../evil.csv").json()["data"]
    stored = list(server.state.services.settings.data_dir.rglob(f"{data['id']}*"))

    assert data["name"] == "evil.csv"
    assert [p.name for p in stored] == [f"{data['id']}.csv"]
    assert stored[0].parent.parent.name == "sessions"


def test_invalid_uploads(user: TestClient) -> None:
    cases = [
        (upload(user, b"a\n1\n", "data.exe"), 415, "UNSUPPORTED_FILE_TYPE"),
        (upload(user, b"PK\x03\x04zip", "data.csv"), 415, "NOT_CSV"),
        (upload(user, b"", "data.csv"), 422, "EMPTY_DATASET"),
        (upload(user, b"a,b\n1\n"), 422, "MALFORMED_CSV"),
        (upload(user, b"a,a\n1,2\n"), 422, "DUPLICATE_COLUMNS"),
        (upload(user, b"a\n1\n", unknown=True), 422, "VALIDATION_ERROR"),
    ]
    for response, status, expected in cases:
        assert (response.status_code, code(response)) == (status, expected), response.text
        assert "Traceback" not in response.text
    assert upload(user, b"a,a\n1,2\n", rename_duplicates=True).status_code == 201


def test_preprocessing_preview(user: TestClient) -> None:
    dataset_id = upload(user, CSV).json()["data"]["id"]
    body = pipeline(dataset_id, ("a", "b"))

    refused = user.post("/api/preprocessing/preview", json=body)
    assert (refused.status_code, code(refused)) == (422, "INFINITE_VALUES")
    assert refused.json()["error"]["details"][0]["field"] == "non_finite"

    body["preprocessing"] |= {"non_finite": "as_missing", "missing": "median"}
    shown = user.post("/api/preprocessing/preview", json=body).json()
    assert shown["data"]["report"]["cells_imputed"] == 2
    assert shown["data"]["head_row_indices"] == [0, 1, 2, 3]
    assert abs(shown["data"]["summaries"][0]["after"]["mean"]) < 1e-12
    assert "VALUES_IMPUTED" in {w["code"] for w in shown["warnings"]}


def test_samples_are_labelled_and_keep_groups_out_of_features(user: TestClient) -> None:
    listed = user.get("/api/datasets/samples").json()["data"]["items"]
    assert {s["name"] for s in listed} == {"iris", "wine", "blobs", "moons"}

    for item in listed:
        data = user.post(f"/api/datasets/samples/{item['name']}").json()["data"]
        kinds = {c["name"]: c["kind"] for c in data["columns"]}
        assert data["is_sample"] and kinds[item["label_column"]] == "text"


def test_one_session_cannot_reach_anothers_dataset(server: FastAPI, user: TestClient) -> None:
    dataset_id = sample(user)
    stranger = new_user(server)

    responses = [
        stranger.get(f"/api/datasets/{dataset_id}"),
        stranger.get(f"/api/datasets/{dataset_id}/preview"),
        stranger.get(f"/api/datasets/{dataset_id}/statistics"),
        stranger.delete(f"/api/datasets/{dataset_id}"),
        stranger.post("/api/preprocessing/preview", json=pipeline(dataset_id)),
        stranger.post(
            "/api/clustering/run",
            json=pipeline(dataset_id, algorithm={"name": "kmeans", "params": {"k": 2}}),
        ),
    ]

    assert [r.status_code for r in responses] == [404] * 6
    assert stranger.get("/api/datasets").json()["data"]["items"] == []
    assert user.get(f"/api/datasets/{dataset_id}").status_code == 200


def test_deleting_data_removes_files(server: FastAPI, user: TestClient) -> None:
    root = server.state.services.settings.data_dir
    first, second = sample(user), sample(user, "iris")

    assert user.delete(f"/api/datasets/{first}").status_code == 204
    assert not list(root.rglob(f"{first}*")) and list(root.rglob(f"{second}*"))
    assert user.delete("/api/session").status_code == 204
    assert not list(root.rglob(f"{second}*"))
    assert user.get("/api/datasets").status_code == 401


def test_idle_datasets_expire(server: FastAPI, user: TestClient) -> None:
    services = server.state.services
    dataset_id = sample(user)

    services.datasets.sweep(now=time.time() + 23 * 3600)
    assert user.get(f"/api/datasets/{dataset_id}").status_code == 200

    services.datasets.sweep(now=time.time() + 25 * 3600)
    assert user.get(f"/api/datasets/{dataset_id}").status_code == 404
    assert not list(services.settings.data_dir.rglob(f"{dataset_id}*"))


def small_server(tmp_path: object) -> Iterator[FastAPI]:
    app = create_app(
        make_settings(tmp_path, limits=Limits(max_upload_bytes=1000), max_datasets_per_session=1)  # type: ignore[arg-type]
    )
    with TestClient(app):
        yield app


def test_size_and_count_limits(tmp_path: object) -> None:
    for app in small_server(tmp_path):
        user = new_user(app)
        over_limit = upload(user, b"a\n" + b"1\n" * 600)
        far_over = upload(user, b"a\n" + b"1\n" * 100_000)

        def chunks() -> Iterator[bytes]:
            for _ in range(100):
                yield b"x" * 10_000

        chunked = user.post(
            "/api/datasets/upload",
            content=chunks(),
            headers={"content-type": "multipart/form-data; boundary=abc"},
        )
        huge_json = user.post("/api/preprocessing/preview", content=b" " * 1_100_000)

        for response in (over_limit, far_over, chunked, huge_json):
            assert response.status_code == 413, response.text
        assert upload(user, b"a\n1\n").status_code == 201
        assert code(upload(user, b"a\n1\n")) == "TOO_MANY_DATASETS"


def test_excel_upload_runs_through_a_worker(user: TestClient) -> None:
    import io

    from openpyxl import Workbook

    from tests.api.helpers import succeed

    book = Workbook()
    for row in [["x", "y"], *[[i, i * 2] for i in range(10)], *[[i + 100, i] for i in range(10)]]:
        book.active.append(row)
    buffer = io.BytesIO()
    book.save(buffer)

    mislabelled = upload(user, buffer.getvalue(), "data.csv")
    wrong_content = upload(user, b"a\n1\n", "data.xlsx")
    accepted = upload(user, buffer.getvalue(), "data.xlsx")

    assert (mislabelled.status_code, code(mislabelled)) == (415, "NOT_CSV")
    assert (wrong_content.status_code, code(wrong_content)) == (415, "NOT_EXCEL")
    assert accepted.status_code == 201, accepted.text
    detail = accepted.json()["data"]
    assert detail["sheet"] == "Sheet" and detail["n_rows"] == 20
    run = succeed(
        user,
        "/api/clustering/run",
        pipeline(detail["id"], algorithm={"name": "kmeans", "params": {"k": 2}}),
    )
    assert sorted(run["run"]["summary"]["sizes"].values()) == [10, 10]
