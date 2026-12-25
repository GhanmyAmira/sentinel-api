import os

# Must be set before importing the app, so the tests never touch the development database.
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", "postgresql+psycopg://sentinel:sentinel@localhost:5432/sentinel_test"
)
os.environ["API_KEY"] = "test-key"

import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app, headers={"X-API-Key": "test-key"}) as test_client:
        yield test_client


@pytest.fixture
def service(client):
    return client.post("/services", json={"name": "demo", "url": "http://demo.test"}).json()