from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def make_settings(data_dir: Path, **overrides: object) -> Settings:
    values: dict = {
        "allowed_hosts": ["testserver"],
        "data_dir": data_dir,
        "workers": 1,
        "warm_workers": False,
    }
    return Settings(**(values | overrides))


@pytest.fixture
def app(tmp_path: Path) -> FastAPI:
    return create_app(make_settings(tmp_path))


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
