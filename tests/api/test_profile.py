"""Profile edits must never change another account or yesterday's targets."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError

import main
from domain.profiles import ProfileEdit, update_profile
from models import Profile, ProfileHistory
from scripts import seed_demo

DAY = "2026-12-20"
YESTERDAY = "2026-12-19"


def read(client):
    response = client.get("/api/profile")
    response.raise_for_status()
    return response.json()


def edit(client, original, **fields):
    payload = {**original["current"], "version": original["version"], **fields}
    return client.put("/api/profile", json=payload)


@pytest.fixture
def today(monkeypatch):
    monkeypatch.setattr(main, "default_date", lambda: DAY)


def test_profile_requires_login_and_first_setup(browser):
    assert browser.get("/profile").url.path == "/login"
    assert browser.get("/api/profile").status_code == 401
    values = dict(weight_kg=72, height_cm=170, age=25, sex="female", activity_factor=1.375)
    no_profile = {"current": values, "version": "none"}
    assert edit(browser, no_profile).status_code == 401
    browser.post("/api/auth/register", json={
        "email": "new@example.org", "password": "a temporary test phrase"
    }).raise_for_status()
    assert "Set your baseline" in browser.get("/profile").text
    assert browser.get("/api/profile").status_code == 404
    assert edit(browser, no_profile).status_code == 404
    browser.post("/api/auth/setup", json=values).raise_for_status()
    assert 'href="/profile"' in browser.get("/legacy").text
    profile = browser.get("/profile").text
    assert "My profile" in profile
    assert profile.count('href="/legacy"') == 2
    assert read(browser)["current"] == values
    assert browser.post("/api/auth/setup", json=values).status_code == 409


def test_edits_preserve_historical_targets_and_all_logs(client, summary, today):
    original = read(client)
    assert original["effective_on"] == DAY
    assert original["history"] == [{"effective_from": None, **original["current"]}]
    for when in (YESTERDAY, DAY):
        client.post("/api/exercise", json={"on_date": when, "duration_min": 60, "rpe": 7}).raise_for_status()
        client.post("/api/food", json={"on_date": when, "raw_text": "100g oats"}).raise_for_status()
    before = summary(YESTERDAY)
    existing = summary(DAY)
    response = edit(client, original, weight_kg=70, height_cm=170, age=25, sex="female", activity_factor=1.2)
    assert response.status_code == 200
    updated = response.json()
    assert updated == read(client)
    assert updated["history"][-1] == {"effective_from": DAY, **updated["current"]}
    assert updated["version"] != original["version"]
    assert summary(YESTERDAY) == before
    after = summary(DAY)
    assert after["profile"] == updated["current"]
    assert after["today"]["fixed_targets"] == {"energy_kcal": 1771, "protein_g": 112, "carb_g": 350}
    assert after["today"]["dynamic_targets"]["protein_g"] == 140
    assert after["food_logs"] == existing["food_logs"]
    assert after["exercise_logs"] == existing["exercise_logs"]
    assert after["series"][:-1] == existing["series"][:-1]
    for metric, field in [("protein", "protein_g"), ("carb", "carb_g"), ("energy", "energy_kcal")]:
        for suffix, key in [("fixed", "fixed_targets"), ("dynamic", "dynamic_targets")]:
            assert after["series"][-1][f"{metric}_{suffix}"] == after["today"][key][field]
            assert after["series"][-2][f"{metric}_{suffix}"] == before["today"][key][field]


def test_daily_boundaries_no_op_and_stale_tabs(client, summary, today, monkeypatch):
    first = read(client)
    assert edit(client, first).json() == first
    second = edit(client, first, weight_kg=75).json()
    assert edit(client, first, weight_kg=74).status_code == 409
    final = edit(client, second, weight_kg=76.5).json()
    assert len(final["history"]) == 2
    assert final["history"][0] == first["history"][0]
    assert summary(DAY)["profile"]["weight_kg"] == 76.5
    monkeypatch.setattr(main, "default_date", lambda: "2026-12-22")
    result = edit(client, final, weight_kg=80).json()
    assert [v["effective_from"] for v in result["history"]] == [None, DAY, "2026-12-22"]
    assert [v["weight_kg"] for v in result["history"]] == [78, 76.5, 80]
    assert summary(YESTERDAY)["profile"]["weight_kg"] == 78
    assert summary("2026-12-21")["profile"]["weight_kg"] == 76.5
    assert summary("2026-12-22")["profile"]["weight_kg"] == 80
    assert summary("2026-12-28", days=7)["series"][0]["protein_fixed"] == 128
    assert summary("2026-12-27", days=7)["series"][0]["protein_fixed"] == 122
    monkeypatch.setattr(main, "default_date", lambda: DAY)
    assert edit(client, result, weight_kg=69).status_code == 409


@pytest.mark.parametrize("changes", [
    {"age": 0}, {"height_cm": -1}, {"weight_kg": 0}, {"activity_factor": 4}, {"sex": "invalid"},
    {"weight_kg": 0.1}, {"user_id": 2}, {"effective_on": "2000-01-01"}, {"version": ""},
])
def test_bad_input_leaves_history_unchanged(client, changes):
    before = read(client)
    response = edit(client, before, **changes)
    assert response.status_code == 422
    assert "input" not in response.text
    assert read(client) == before


def test_profile_isolation_and_request_protection(client, today):
    own = edit(client, read(client), weight_kg=69).json()
    with TestClient(main.app, base_url="https://testserver",
                    headers={"X-Requested-With": "XMLHttpRequest"}) as other:
        other.post("/api/auth/register", json={
            "email": "other@example.org", "password": "another test passphrase"
        }).raise_for_status()
        other.post("/api/auth/setup", json={**own["current"], "weight_kg": 55}).raise_for_status()
        theirs = read(other)
        assert [p["weight_kg"] for p in theirs["history"]] == [55]
        assert edit(other, theirs, weight_kg=60).status_code == 200
        assert read(client) == own
        assert other.get("/api/profile", headers={"X-Account-ID": "1"}).status_code == 401
        del other.headers["X-Requested-With"]
        assert edit(other, read(other), weight_kg=65).status_code == 403
        assert read(other)["current"]["weight_kg"] == 60


@pytest.mark.parametrize("old_height", [None, 0])
def test_complete_missing_legacy_values(client, session, summary, old_height):
    original = session.get(Profile, 1)
    original.height_cm = old_height
    original.hr_rest = 57
    session.commit()
    assert client.get("/api/summary").status_code == 409
    result = edit(client, read(client), height_cm=182).json()
    assert len(result["history"]) == 1
    assert summary(DAY)["profile"]["height_cm"] == 182
    session.expire_all()
    assert session.get(Profile, 1).hr_rest == 57


def test_demo_uses_reference_date_and_preserves_heavy_week(client, summary, monkeypatch, sign_in_owner):
    seed_demo.main()
    monkeypatch.setenv("FYP_DB_ENV", "demo")
    sign_in_owner()
    heavy = summary("2026-11-21")
    original = read(client)
    assert original["effective_on"] == "2026-11-28"
    assert edit(client, original, weight_kg=72).status_code == 200
    assert summary("2026-11-28")["profile"]["weight_kg"] == 72
    assert summary("2026-11-21") == heavy


def test_archive_failure_rolls_back_both_writes(session):
    user = session.get(Profile, 1)
    incoming = ProfileEdit(weight_kg=65, height_cm=175, age=32, sex="male",
                           activity_factor=1.2, version=user.updated_at)

    def simulate_failure(mapper, connection, target):
        raise IntegrityError("failed archive", {}, RuntimeError())

    event.listen(ProfileHistory, "before_insert", simulate_failure)
    try:
        with pytest.raises(IntegrityError):
            update_profile(session, 1, incoming, DAY)
        session.rollback()
    finally:
        event.remove(ProfileHistory, "before_insert", simulate_failure)
    assert session.get(Profile, 1).weight_kg == 78
    assert session.scalar(select(ProfileHistory)) is None
