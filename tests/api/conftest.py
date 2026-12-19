"""HTTP requests run in-process against a disposable SQLite database."""

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture
def client(seeded_db):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def summary(client):
    """Fetch one selected date and check the response before reading its data."""
    def fetch(on_date="2026-12-20", days=7):
        response = client.get("/api/summary", params={"on_date": on_date, "days": days})
        assert response.status_code == 200, response.text
        return response.json()

    return fetch
