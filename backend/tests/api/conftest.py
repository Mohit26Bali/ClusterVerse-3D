from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import create_app
from tests.api.helpers import new_user
from tests.conftest import make_settings


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[FastAPI]:
    """One running application with one worker process, shared by a test module."""
    app = create_app(make_settings(tmp_path_factory.mktemp("data")))
    with TestClient(app):
        yield app


@pytest.fixture
def user(server: FastAPI) -> TestClient:
    return new_user(server)
