"""Stage 3.2 stores the inputs as recorded. Training load is still session-RPE."""
from unittest.mock import Mock

import pytest
from sqlalchemy import select

import main
from models import ExerciseLog, Profile, ProfileHistory, User

DAY = "2026-12-20"
SESSION = {"on_date": DAY, "session_type": "running", "duration_min": 30, "rpe": 6}
READINGS = {
    "average": {"bpm": 150, "source": "device_reading"},
    "resting": {"bpm": 55, "source": "manual"},
}


def record(client, heart_rate, **changes):
    return client.post("/api/exercise", json={**SESSION, "heart_rate": heart_rate, **changes})


def change_profile(client, **changes):
    profile = client.get("/api/profile").json()
    client.put("/api/profile", json={
        **profile["current"], **changes, "version": profile["version"],
    }).raise_for_status()


@pytest.mark.parametrize("rates", [{}, {"average": None, "estimate_for_age": None}])
def test_empty_heart_rate_skips_timeline(client, session, monkeypatch, rates):
    session.delete(session.get(Profile, 1))
    session.commit()
    timeline = Mock(wraps=main.load_timeline)
    monkeypatch.setattr(main, "load_timeline", timeline)
    response = record(client, rates)
    timeline.assert_not_called()
    response.raise_for_status()
    assert "heart_rate" not in response.json()
    assert response.json()["session_rpe"] == 180


@pytest.mark.parametrize("problem", ["missing", "incomplete", "invalid_history"])
def test_heart_rate_requires_valid_profile_before_writing(client, session, problem):
    profile = session.get(Profile, 1)
    if problem == "missing":
        session.delete(profile)
    elif problem == "incomplete":
        profile.sex = None
    else:
        session.add(ProfileHistory(user_id=1, valid_until="2026-12-21", age=22, sex="unknown",
                                   weight_kg=72, height_cm=175, activity_factor=1.5))
    session.commit()
    ids = select(ExerciseLog.id).order_by(ExerciseLog.id)
    before = session.scalars(ids).all()
    for rates in ({"average": {"bpm": 145}}, {"estimate_for_age": 22}):
        response = record(client, rates)
        assert response.status_code == 409
        expected = ("The profile for this training date is incomplete." if problem == "invalid_history"
                    else "Complete your profile before recording heart rate.")
        assert response.json()["detail"] == expected
        assert session.scalars(ids).all() == before


def test_session_snapshot_survives_same_day_edits_and_backdating(client, session, summary, monkeypatch):
    monkeypatch.setattr(main, "default_date", lambda: DAY)
    initial = record(client, {**READINGS, "estimate_for_age": 22})
    initial.raise_for_status()
    expected = {**READINGS, "maximum": {"bpm": 192.6, "source": "tanaka_2001", "age": 22},
                "profile_sex": "male"}
    assert initial.json()["heart_rate"] == expected
    assert initial.json()["source"] == "manual"
    assert session.get(ExerciseLog, initial.json()["id"]).trimp == initial.json()["trimp"] == 49.9

    change_profile(client, age=30, sex="female")
    change_profile(client, age=31)
    before = summary(DAY)
    assert before["exercise_logs"][0]["heart_rate"] == expected
    assert record(client, {"estimate_for_age": 22}).status_code == 409
    assert summary(DAY) == before

    # A new backdated entry uses the profile effective before the two edits.
    past = record(client, {**READINGS, "estimate_for_age": 22}, on_date="2026-12-19")
    past.raise_for_status()
    assert summary("2026-12-19")["exercise_logs"][0]["heart_rate"] == expected
    current = record(client, {**READINGS, "estimate_for_age": 31})
    current.raise_for_status()
    new, old = summary(DAY)["exercise_logs"]
    assert new["heart_rate"]["maximum"] == {"bpm": 186.3, "source": "tanaka_2001", "age": 31}
    assert new["heart_rate"]["profile_sex"] == "female"
    assert old["heart_rate"] == expected
    assert old["trimp"] == 49.9 and new["trimp"] == 62.5


def test_manual_max_and_sources_do_not_change_load_or_targets(client, summary):
    first = client.post("/api/exercise", json=SESSION).json()
    assert "heart_rate" not in first
    baseline = summary(DAY)
    client.delete(f"/api/exercise/{first['id']}").raise_for_status()
    rates = {**READINGS, "maximum": {"bpm": 195.5, "source": "manual"}}
    added = record(client, rates)
    added.raise_for_status()
    saved = summary(DAY)
    row, = saved["exercise_logs"]
    assert row["heart_rate"] == added.json()["heart_rate"] == {**rates, "profile_sex": "male"}
    assert row["session_rpe"] == 180
    # Only the new parallel TRIMP view should differ.
    for measured, empty in zip([saved["today"], *saved["series"]],
                               [baseline["today"], *baseline["series"]], strict=True):
        measured.pop("trimp")
        empty.pop("trimp")
        assert measured == empty
    client.delete(f"/api/exercise/{row['id']}").raise_for_status()
    assert summary(DAY)["exercise_logs"] == []


@pytest.mark.parametrize("kind", ["average", "resting", "maximum"])
def test_partial_values_stay_partial_even_with_legacy_profile_values(client, session, summary, kind):
    profile = session.get(Profile, 1)
    profile.hr_rest, profile.hr_max = 60, 190
    session.commit()
    record(client, {kind: {"bpm": 100}}).raise_for_status()
    row, = summary(DAY)["exercise_logs"]
    assert row["heart_rate"] == {kind: {"bpm": 100, "source": "manual"}, "profile_sex": "male"}


@pytest.mark.parametrize("rates", [
    {"average": {"bpm": 0}}, {"maximum": {"bpm": 300.1}}, {"resting": {"bpm": -1}},
    {"average": {"bpm": True}}, {"average": {"bpm": "120"}}, {"resting": {"bpm": 55.55}},
    {"average": {"source": "device_reading"}}, {"resting": {"bpm": 55, "source": "device"}},
    {"maximum": {"bpm": 190, "source": "tanaka_2001"}},
    {"maximum": {"bpm": 190}, "estimate_for_age": 22},
    {"estimate_for_age": True}, {"average": {"bpm": 194}, "estimate_for_age": 22},
    {"average": {"bpm": 180}, "maximum": {"bpm": 179}},
    {"resting": {"bpm": 90}, "maximum": {"bpm": 90}},
    {"resting": {"bpm": 100}, "average": {"bpm": 99}},
    {"profile_sex": "female"}, {"trimp": 100},
])
def test_invalid_or_forged_inputs_never_write(client, summary, rates):
    before = summary(DAY)
    assert record(client, rates).status_code == 422
    assert summary(DAY) == before


@pytest.mark.parametrize("age,allowed", [(17, False), (18, True), (81, True), (82, False)])
def test_age_limit_only_applies_to_estimates(client, monkeypatch, age, allowed):
    monkeypatch.setattr(main, "default_date", lambda: DAY)
    change_profile(client, age=age)
    manual = {"maximum": {"bpm": 180, "source": "device_reading"}}
    assert record(client, manual).json()["heart_rate"]["maximum"] == manual["maximum"]
    assert record(client, {"estimate_for_age": age}).status_code == (200 if allowed else 422)


def test_historical_readings_are_private_and_not_relabelled(session, client, summary):
    other = User(email="other@example.org", password_hash="fixture")
    session.add(other)
    session.flush()
    stamp = DAY + "T18:00:00"
    foreign = ExerciseLog(user_id=other.id, performed_at=stamp, hr_avg=165)
    session.add_all([foreign, ExerciseLog(user_id=1, performed_at=stamp, hr_avg=144, trimp=99)])
    session.commit()
    assert client.delete(f"/api/exercise/{foreign.id}").status_code == 404
    row, = summary(DAY)["exercise_logs"]
    assert row["heart_rate"] == {"average": {"bpm": 144, "source": None}}
    assert row["trimp"] is None and "profile sex" in row["trimp_reason"]
