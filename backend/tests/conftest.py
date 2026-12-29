from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from vsm.api.app import create_app
from vsm.persistence.store import Store


@pytest.fixture(scope="session")
def store(tmp_path_factory: pytest.TempPathFactory) -> Store:
    s = Store(f"sqlite:///{(tmp_path_factory.mktemp('data') / 'maps.db').as_posix()}")
    s.create_schema()
    return s


@pytest.fixture()
def client(store: Store) -> TestClient:
    return TestClient(create_app(store), base_url="http://localhost")
