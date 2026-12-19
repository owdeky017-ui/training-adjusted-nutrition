"""HTTP requests run in-process against a disposable SQLite database."""

from collections import OrderedDict

import pytest
from fastapi.testclient import TestClient

import auth
from main import app
from scripts.activate_owner import activate


@pytest.fixture
def browser(seeded_db, monkeypatch):
    monkeypatch.setattr(auth, "_attempts", OrderedDict())
    with TestClient(app, base_url="https://testserver",
                    headers={"X-Requested-With": "XMLHttpRequest"}) as test_client:
        yield test_client


@pytest.fixture
def sign_in_owner(browser):
    def sign_in():
        credentials = {"email": "owner@example.org", "password": "test fixture only 123"}
        activate(auth.Registration(**credentials))
        response = browser.post("/api/auth/login", json=credentials)
        assert response.status_code == 200, response.text
        return browser

    return sign_in


@pytest.fixture
def client(sign_in_owner):
    return sign_in_owner()


@pytest.fixture
def summary(client):
    """Fetch one selected date and check the response before reading its data."""
    def fetch(on_date="2026-12-20", days=7):
        response = client.get("/api/summary", params={"on_date": on_date, "days": days})
        assert response.status_code == 200, response.text
        return response.json()

    return fetch
