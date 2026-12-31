import pytest

from models import ExerciseLog, FoodLog, Profile, User
from scripts import seed_demo


def test_dashboard_renders_selected_date(client):
    response = client.get("/legacy", params={"on_date": "2026-12-20"})
    assert response.status_code == 200
    assert 'value="2026-12-20"' in response.text


def test_compact_iso_date_round_trips_through_both_logs(client, summary):
    day = "2026-12-20"
    compact = "20261220"
    client.post("/api/food", json={"on_date": compact, "raw_text": "100g oats"}).raise_for_status()
    result = client.post("/api/exercise", json={"on_date": compact, "duration_min": 60, "rpe": 7})
    result.raise_for_status()
    data = summary(day)
    assert len(data["food_logs"]) == len(data["exercise_logs"]) == 1
    assert data["food_logs"][0]["logged_at"] == f"{day}T12:00:00"
    workout = data["exercise_logs"][0]
    assert isinstance(workout.pop("id"), int)
    assert workout == {
        "performed_at": f"{day}T18:00:00", "session_type": "general", "source": "manual",
        "duration_min": 60, "rpe": 7, "session_rpe": 420,
        "trimp": None, "trimp_reason": "Missing average HR, resting HR, maximum HR, profile sex.",
    }
    assert data["today"]["load"]["acute"] == 420
    assert result.json()["on_date"] == day
    assert f'value="{day}"' in client.get("/legacy", params={"on_date": compact}).text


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


@pytest.mark.parametrize("protein, fixed_status", [(125, "on target"), (139, "over")])
def test_protein_warning_matches_history_and_requires_complete_logs(
    summary, session, protein, fixed_status
):
    day = "2026-12-20"
    session.add_all([
        ExerciseLog(user_id=1, performed_at=f"{day}T08:00:00", duration_min=60, rpe=7),
        FoodLog(user_id=1, logged_at=f"{day}T12:00:00", raw_text="meal",
                kcal=1500, protein_g=protein, carb_g=200),
    ])
    session.commit()
    complete = summary(day)
    today = complete["today"]
    assert today["fixed_deviation"]["protein_g"]["status"] == fixed_status
    assert today["deviation"]["protein_g"]["status"] == "under"
    assert today["false_green"] is complete["series"][-1]["false_green"] is True
    assert summary("2026-12-21")["series"][-2]["false_green"] is True

    # One food with two missing values counts once, even when protein is known.
    extra = FoodLog(user_id=1, logged_at=f"{day}T18:00:00", raw_text="snack", protein_g=0)
    session.add(extra)
    session.commit()
    partial = summary(day)
    assert partial["today"]["incomplete_food_count"] == 1
    assert partial["today"]["false_green"] is partial["series"][-1]["false_green"] is False
    history = summary("2026-12-21")["series"]
    assert history[-2]["date"] == day
    assert history[-2]["false_green"] is False
    assert history[-2]["incomplete_food_count"] == 1
    assert history[-1]["incomplete_food_count"] == 0

    extra.kcal, extra.carb_g = 40, 10
    session.commit()
    assert summary("2026-12-21")["series"][-2]["false_green"] is True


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
