"""Stage 4.4a. See docs/nutrition-parameters.md for the independent arithmetic."""

import csv
from itertools import product
from pathlib import Path

import pytest

from models import ExerciseLog, Profile


DAY = "2026-11-27"
REFERENCE = Path(__file__).resolve().parents[2] / "docs" / "nutrition-parameters.csv"
GOALS = ("maintain", "muscle_gain", "fat_loss", "legacy_unknown")
FIXED = (2771, 125, 390)
FIELDS = ("energy_kcal", "protein_g", "carb_g")


def scenarios():
    with REFERENCE.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    assert len({row["case"] for row in rows}) == len(rows) == 14
    return rows


def record_sessions(client, session, row):
    for date, field in (("2026-11-13", "older_min"), ("2026-11-26", "yesterday_min")):
        minutes = int(row[field])
        if minutes:
            client.post("/api/exercise", json={
                "on_date": date, "duration_min": minutes, "rpe": 6,
            }).raise_for_status()

    for index in (1, 2):
        kind = row[f"type_{index}"]
        if not kind:
            continue
        values = dict(duration_min=int(row[f"min_{index}"]), rpe=int(row[f"rpe_{index}"]))
        if kind == "NULL":
            # Simulate a row that predates the session type column.
            session.add(ExerciseLog(user_id=1, performed_at=DAY + "T18:00:00", **values))
            session.commit()
        else:
            if row["case"] != "default":
                values["session_type"] = kind
            response = client.post("/api/exercise", json={"on_date": DAY, **values})
            response.raise_for_status()
            assert response.json()["session_type"] == kind


@pytest.mark.parametrize("row", scenarios(), ids=lambda row: row["case"])
def test_parameter_matrix(client, session, summary, row):
    record_sessions(client, session, row)
    ratio = float(row["ratio"]) if row["ratio"] else None
    load = dict(acute=int(row["acute"]), chronic=int(row["chronic"]), ratio=ratio, phase=row["phase"])
    dynamic = tuple(int(row[field]) for field in FIELDS)

    # These columns are only available through the disposable database fixture.
    profile = session.get(Profile, 1)
    for goal, protein in product(GOALS, (1.6, 1.8)):
        profile.goal_type = goal
        profile.protein_g_per_kg = protein
        session.commit()

        today = summary(DAY)["today"]
        assert today["load"] == load, (goal, protein)
        history = summary("2026-11-28", days=28)["series"][-2]
        assert (history["date"], history["ratio"], history["phase"]) == (DAY, ratio, row["phase"])
        for mode, expected in (("fixed", FIXED), ("dynamic", dynamic)):
            targets = today[f"{mode}_targets"]
            assert tuple(targets[key] for key in FIELDS) == expected, (goal, protein, mode)
            point = tuple(history[f"{key}_{mode}"] for key in ("energy", "protein", "carb"))
            assert point == expected, (goal, protein, mode)


@pytest.mark.parametrize("extra", [{"goal_type": "muscle_gain"}, {"protein_g_per_kg": 1.8}])
def test_stored_parameters_are_outside_profile_forms(browser, session, extra):
    registration = browser.post("/api/auth/register", json={
        "email": "parameters@example.org", "password": "synthetic E3 fixture",
    })
    registration.raise_for_status()
    fields = dict(weight_kg=78, height_cm=178, age=22, sex="male", activity_factor=1.55)
    assert browser.post("/api/auth/setup", json={**fields, **extra}).status_code == 422
    browser.post("/api/auth/setup", json=fields).raise_for_status()
    before = browser.get("/api/profile").json()
    assert before["current"] == fields
    edit = {**fields, "weight_kg": 80, "version": before["version"], **extra}
    assert browser.put("/api/profile", json=edit).status_code == 422
    assert browser.get("/api/profile").json() == before
    profile = session.get(Profile, registration.json()["id"])
    assert (profile.goal_type, profile.protein_g_per_kg) == ("maintain", 1.6)
