"""Tests use synthetic credentials and isolated SQLite databases."""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import auth
from main import app
from models import LoginSession, User
from scripts.activate_owner import activate

CREDS = {"email": "Student@example.org", "password": "fixture secret long enough"}
PROFILE = {"weight_kg": 68, "height_cm": 175, "age": 22, "sex": "male", "activity_factor": 1.55}


def test_anonymous_visitor_gets_login_and_no_private_data(browser):
    response = browser.get("/legacy")
    assert response.url.path == "/login"
    assert 'autocomplete="current-password"' in response.text
    assert "Create account" in browser.get("/register").text
    for url in ["/api/auth/me", "/api/summary"]:
        assert browser.get(url).status_code == 401
    for url, body in [("/api/food", {"raw_text": "oats"}),
                      ("/api/exercise", {"rpe": 7, "duration_min": 30}),
                      ("/api/auth/setup", PROFILE)]:
        assert browser.post(url, json=body).status_code == 401
    for kind in ("exercise", "food"):
        assert browser.delete(f"/api/{kind}/1").status_code == 401


def test_registration_and_first_profile(browser, session):
    response = browser.post("/api/auth/register", json=CREDS)
    assert response.status_code == 201
    account = response.json()
    assert account == {"id": 2, "email": "student@example.org", "profile_ready": False}
    assert "no-store" in response.headers["cache-control"]
    cookie = response.headers["set-cookie"].lower()
    assert all(flag in cookie for flag in ["httponly", "samesite=lax", "secure"])
    user = session.get(User, account["id"])
    assert user.password_hash.startswith("$argon2id$")
    assert auth.hasher.verify(user.password_hash, CREDS["password"])
    saved = session.scalar(select(LoginSession))
    assert saved.token_hash == auth._digest(browser.cookies[auth.COOKIE])
    assert saved.token_hash != browser.cookies[auth.COOKIE]
    assert "Set your baseline" in browser.get("/legacy").text
    assert browser.get("/api/summary").status_code == 404
    assert browser.post("/api/auth/setup", json={**PROFILE, "weight_kg": 0}).status_code == 422
    assert browser.post("/api/auth/setup", json={**PROFILE, "weight_kg": 0.1}).status_code == 422
    assert browser.post("/api/auth/setup", json=PROFILE).status_code == 201
    assert browser.post("/api/auth/setup", json=PROFILE).status_code == 409
    assert browser.get("/api/auth/me").json()["profile_ready"] is True
    assert browser.get("/api/summary").json()["today"]["date"] == date.today().isoformat()
    assert browser.get("/api/summary?on_date=2026-11-07").json()["food_logs"] == []
    for path in ("/login", "/register"):
        redirect = browser.get(path, follow_redirects=False)
        assert redirect.status_code == 303
        assert redirect.headers["location"] == "/"
    assert "Sign out" in browser.get("/legacy").text


@pytest.mark.parametrize("data", [
    {"email": "not-an-email"}, {"password": "too short"}, {"password": " " * 16},
    {"password": "x" * 129}, {"user_id": 1},
])
def test_registration_validation_does_not_echo_input(browser, data):
    payload = {**CREDS, **data}
    response = browser.post("/api/auth/register", json=payload)
    assert response.status_code == 422
    assert payload["password"] not in response.text
    assert "input" not in response.text
    assert not browser.cookies


def test_case_insensitive_duplicate_and_login(browser):
    assert browser.post("/api/auth/register", json=CREDS).status_code == 201
    normalised = {**CREDS, "email": CREDS["email"].upper()}
    assert browser.post("/api/auth/register", json=normalised).status_code == 409
    assert browser.post("/api/auth/logout").status_code == 200
    wrong = browser.post("/api/auth/login", json={**CREDS, "password": "incorrect"})
    missing = browser.post("/api/auth/login", json={**CREDS, "email": "unknown@example.org"})
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json() == missing.json()
    assert browser.post("/api/auth/login", json=normalised).status_code == 200
    assert browser.get("/api/auth/me").json()["email"] == "student@example.org"


def test_session_rotation_revocation_and_expiry(browser, session):
    browser.post("/api/auth/register", json=CREDS).raise_for_status()
    first = browser.cookies[auth.COOKIE]
    browser.post("/api/auth/login", json=CREDS).raise_for_status()
    second = browser.cookies[auth.COOKIE]
    assert first != second
    assert session.get(LoginSession, auth._digest(first)) is None
    browser.post("/api/auth/logout").raise_for_status()
    assert not browser.cookies
    assert session.get(LoginSession, auth._digest(second)) is None
    assert browser.get("/api/auth/me").status_code == 401
    browser.post("/api/auth/login", json=CREDS).raise_for_status()
    session.get(LoginSession, auth._digest(browser.cookies[auth.COOKIE])).expires_at = 0
    session.commit()
    assert browser.get("/api/auth/me").status_code == 401
    assert browser.get("/legacy").url.path == "/login"


def test_request_origin_and_tab_identity(client):
    assert client.post("/api/auth/logout", headers={"Origin": "https://other.example"}).status_code == 403
    # A different port can be same-site while still being a different origin.
    other_port = {"Origin": "https://testserver:5173", "Sec-Fetch-Site": "same-site"}
    assert client.post("/api/auth/logout", headers=other_port).status_code == 403
    assert client.post("/api/auth/logout", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.get("/api/summary", headers={"X-Account-ID": "999"}).status_code == 401
    del client.headers["X-Requested-With"]
    assert client.post("/api/auth/logout").status_code == 403
    assert client.get("/api/auth/me").status_code == 200


def test_accounts_only_see_their_own_totals_and_records(client):
    day = "2026-11-07"
    url = f"/api/summary?on_date={day}&days=7"
    before = client.get(url).json()
    assert len(before["food_logs"]) == 3
    with TestClient(app, base_url="https://testserver",
                    headers={"X-Requested-With": "XMLHttpRequest"}) as other:
        other.post("/api/auth/register", json=CREDS).raise_for_status()
        other.post("/api/auth/setup", json=PROFILE).raise_for_status()
        assert other.get(url).json()["food_logs"] == []
        other.post("/api/food", json={"on_date": day, "raw_text": "100g oats"}).raise_for_status()
        other.post("/api/exercise", json={"on_date": day, "duration_min": 30, "rpe": 5,
                                          "exercise_id": 1, "session_type": "strength",
                                          "sets": 3, "reps": 5, "weight_kg": 60}).raise_for_status()
        data = other.get(url).json()
        assert data["today"]["intake"]["energy_kcal"] == 375
        assert data["today"]["load"]["acute"] == 150
        assert data["exercise_logs"][0]["exercise"]["name"] == "Barbell Squat"
        assert data["exercise_logs"][0]["volume_load"] == 900
        for kind in ("food", "exercise"):
            key = data[f"{kind}_logs"][0]["id"]
            assert client.delete(f"/api/{kind}/{key}").status_code == 404
        assert other.get(url).json() == data
        assert client.get(url).json() == before


def test_original_account_cannot_be_activated_twice(client):
    with pytest.raises(ValueError, match="No unclaimed"):
        activate(auth.Registration(**CREDS))
    assert client.get("/api/auth/me").json()["email"] == "owner@example.org"


def test_rate_limit(browser):
    for _ in range(15):
        assert browser.post("/api/auth/login", json=CREDS).status_code == 401
    assert browser.post("/api/auth/login", json=CREDS).status_code == 429
