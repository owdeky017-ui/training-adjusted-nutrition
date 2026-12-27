"""One session drives one load regardless of its optional activity details."""
import csv
import io

import pytest

DAY = "2026-12-20"
SESSION = {"on_date": DAY, "duration_min": 30, "rpe": 6}


def test_strength_volume_and_reported_energy_do_not_change_targets(client, summary):
    squat = {**SESSION, "session_type": "strength", "exercise_id": 1}
    baseline = client.post("/api/exercise", json=squat).json()
    without_details = summary(DAY)
    client.delete(f"/api/exercise/{baseline['id']}").raise_for_status()

    details = {"sets": 4, "reps": 8, "weight_kg": 80, "workout_kcal": 225}
    saved = client.post("/api/exercise", json={**squat, **details}).json()
    assert saved["volume_load"] == 2560 and saved["session_rpe"] == 180
    data = summary(DAY)
    row, = data["exercise_logs"]
    assert row == {key: value for key, value in saved.items() if key != "on_date"}
    assert details.items() <= row.items()
    assert data["today"] == without_details["today"]
    assert data["series"] == without_details["series"]
    assert data["today"]["load"]["acute"] == 180
    assert data["today"]["intake"]["energy_kcal"] == 0


def test_partial_sets_are_preserved_and_zero_weight_is_distinct_from_missing(client, summary):
    bodyweight = {**SESSION, "session_type": "strength", "sets": 3, "reps": 10}
    client.post("/api/exercise", json=bodyweight).raise_for_status()
    client.post("/api/exercise", json={**bodyweight, "weight_kg": 0, "workout_kcal": 0}).raise_for_status()
    complete, partial = summary(DAY)["exercise_logs"]
    assert (partial["sets"], partial["reps"]) == (3, 10)
    assert partial.get("volume_load") is None and partial.get("workout_kcal") is None
    assert complete["volume_load"] == complete["weight_kg"] == complete["workout_kcal"] == 0


@pytest.mark.parametrize("kind, distance", [("running", 0.001), ("cycling", 42.195)])
def test_distance_survives_reload_and_deletion_restores_summary(client, summary, kind, distance):
    before = summary(DAY)
    payload = {**SESSION, "session_type": kind, "distance_km": distance}
    saved = client.post("/api/exercise", json=payload).json()
    row, = summary(DAY)["exercise_logs"]
    assert row["distance_km"] == distance and row["session_rpe"] == 180
    assert row.get("volume_load") is None
    client.delete(f"/api/exercise/{saved['id']}").raise_for_status()
    assert summary(DAY) == before


def test_invalid_activity_details_are_rejected_before_writing(client, summary):
    invalid = [
        ("strength", "sets", True), ("strength", "sets", 0), ("strength", "sets", 101),
        ("strength", "reps", 1.5), ("strength", "reps", 1001),
        ("strength", "weight_kg", -1), ("strength", "weight_kg", 2001),
        ("strength", "weight_kg", 0.001), ("strength", "volume_load", 1000),
        ("running", "distance_km", 0), ("running", "distance_km", 0.0001),
        ("cycling", "distance_km", 1001), ("cycling", "distance_km", True),
        ("general", "workout_kcal", -1), ("other", "workout_kcal", 20001),
        ("running", "sets", 1), ("basketball", "reps", 8), ("cycling", "weight_kg", 0),
        ("strength", "distance_km", 5), ("general", "distance_km", 1),
    ]
    for kind, field, value in invalid:
        payload = {**SESSION, "session_type": kind, field: value}
        assert client.post("/api/exercise", json=payload).status_code == 422, payload
    assert summary(DAY)["exercise_logs"] == []


def test_csv_keeps_exercise_energy_separate_from_food_and_exports_details(client):
    strength = {**SESSION, "session_type": "strength", "exercise_id": 1, "sets": 3, "reps": 5,
                "weight_kg": 62.25, "workout_kcal": 170}
    run = {**SESSION, "session_type": "running", "distance_km": 5.125}
    client.post("/api/exercise", json=strength).raise_for_status()
    client.post("/api/exercise", json=run).raise_for_status()
    client.post("/api/food", json={"on_date": DAY, "raw_text": "100g oats"}).raise_for_status()
    response = client.get("/api/logs/export.csv", params={"start": DAY, "end": DAY})
    food, lift, cardio = csv.DictReader(io.StringIO(response.text))
    assert lift["exercise"] == "Barbell Squat"
    assert food["exercise"] == cardio["exercise"] == ""
    assert all(None not in row and None not in row.values() for row in (food, lift, cardio))
    assert food["kcal"] and food["workout_kcal"] == ""
    assert lift["kcal"] == "" and lift["workout_kcal"] == "170"
    assert (lift["sets"], lift["reps"], lift["weight_kg"], lift["volume_load"]) == ("3", "5", "62.25", "933.75")
    assert cardio["distance_km"] == "5.125" and cardio["sets"] == ""


@pytest.mark.parametrize("kind,field,value", [
    ("running", "distance_km", 5.1), ("cycling", "distance_km", 10.2),
    ("strength", "weight_kg", 29.99), ("strength", "weight_kg", 57.35),
])
def test_decimal_values_and_24_minutes_round_trip(client, summary, kind, field, value):
    body = {**SESSION, "session_type": kind, "duration_min": 24, field: value}
    client.post("/api/exercise", json=body).raise_for_status()
    row, = summary(DAY)["exercise_logs"]
    assert (row[field], row["duration_min"], row["session_rpe"]) == (value, 24, 144)


@pytest.mark.parametrize("kind,field", [("cycling", "sets"), ("basketball", "reps"),
                                         ("running", "weight_kg"), ("strength", "distance_km")])
def test_incompatible_fields_get_safe_field_level_errors(client, kind, field):
    response = client.post("/api/exercise", json={**SESSION, "session_type": kind, field: 3})
    assert response.status_code == 422
    assert response.json()["fields"] == [field]
    assert "3" not in response.json()["detail"]


def test_csv_escapes_external_exercise_names(client, session):
    from models import Exercise

    session.get(Exercise, 1).name = "=Example, external"
    session.commit()
    client.post("/api/exercise", json={**SESSION, "exercise_id": 1}).raise_for_status()
    report = client.get("/api/logs/export.csv", params={"start": DAY, "end": DAY})
    row, = csv.DictReader(io.StringIO(report.text))
    assert row["exercise"] == "'=Example, external"
