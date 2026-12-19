import pytest

from models import ExerciseLog, FoodLog, Profile, User
from scripts import seed_demo


def test_dashboard_renders_selected_date(client):
    response = client.get("/", params={"on_date": "2026-12-20"})
    assert response.status_code == 200
    assert 'value="2026-12-20"' in response.text


def test_empty_day(summary):
    day = summary()["today"]
    assert day["load"]["phase"] == "baseline"
    for key, goal in day["dynamic_targets"].items():
        assert day["deviation"][key]["remaining"] == goal
    assert day["incomplete_food_count"] == 0


@pytest.mark.parametrize("requested, expected", [(1, 7), (28, 28), (61, 60)])
def test_trend_span(summary, requested, expected):
    data = summary(days=requested)
    assert len(data["series"]) == expected
    assert data["series"][-1]["date"] == data["today"]["date"]


def test_invalid_date(client):
    response = client.get("/api/summary", params={"on_date": "2026-13-01"})
    assert response.status_code == 400


def test_missing_profile(client, session):
    session.delete(session.get(Profile, 1))
    session.commit()
    response = client.get("/api/summary")
    assert response.status_code == 404
    assert response.json()["detail"] == "Profile not found"


def test_demo_phases_and_protein_warning(summary, monkeypatch, sign_in_owner):
    seed_demo.main()
    monkeypatch.setenv("FYP_DB_ENV", "demo")
    sign_in_owner()
    normal = summary("2026-11-14")["today"]
    heavy = summary("2026-11-21")["today"]
    light = summary("2026-11-28")["today"]
    assert [day["load"]["phase"] for day in (normal, heavy, light)] == ["normal", "high", "deload"]
    assert heavy["fixed_deviation"]["protein_g"]["status"] == "on target"
    assert heavy["deviation"]["protein_g"]["status"] == "under"
    assert heavy["false_green"] is True
    assert normal["false_green"] is False
    assert light["false_green"] is False


def test_other_users_logs_excluded_and_cannot_be_deleted(client, summary, session):
    """Only the authenticated account owns its records."""
    before = summary()
    other = User(email="second@example.org", password_hash="fixture")
    session.add(other)
    session.flush()
    timestamp = "2026-12-20T12:00:00"
    entry = FoodLog(user_id=other.id, logged_at=timestamp, raw_text="oats", kcal=100)
    workout = ExerciseLog(user_id=other.id, performed_at=timestamp, duration_min=60, rpe=7)
    session.add_all([entry, workout])
    session.flush()
    food_id, workout_id = entry.id, workout.id
    session.commit()

    assert summary() == before
    assert client.delete(f"/api/food/{food_id}").status_code == 404
    assert client.delete(f"/api/exercise/{workout_id}").status_code == 404
    session.expire_all()
    assert session.get(FoodLog, food_id) is not None
    assert session.get(ExerciseLog, workout_id) is not None
