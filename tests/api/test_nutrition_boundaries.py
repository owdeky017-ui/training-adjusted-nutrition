"""Stage 4.2. Expected values are worked out in docs/nutrition-boundaries.md."""

import csv
from datetime import date, timedelta
from pathlib import Path

import pytest

import main


SESSION_DAY = "2026-11-27"
EDIT_DAY = "2026-11-28"
NEXT_DAY = "2026-11-29"
FIXED = (2771, 125, 390)
FIELDS = ("energy_kcal", "protein_g", "carb_g")
REFERENCE = Path(__file__).resolve().parents[2] / "docs" / "nutrition-boundaries.csv"


def reference_cases():
    with REFERENCE.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    assert len({row["case"] for row in rows}) == len(rows) == 13
    return rows


def check_point(row, day, ratio, phase, fixed, dynamic):
    assert (row["date"], row["ratio"], row["phase"]) == (day, ratio, phase)
    for mode, expected in (("fixed", fixed), ("dynamic", dynamic)):
        assert tuple(row[f"{metric}_{mode}"] for metric in ("energy", "protein", "carb")) == expected


def check_day(data, day, weight, load, fixed, dynamic):
    acute, chronic, ratio, phase = load
    assert data["profile"]["weight_kg"] == weight
    today = data["today"]
    assert today["date"] == day
    assert today["load"] == dict(acute=acute, chronic=chronic, ratio=ratio, phase=phase)
    assert today["fixed_targets"] == dict(zip(FIELDS, fixed, strict=True))
    assert today["dynamic_targets"] == dict(zip(FIELDS, dynamic, strict=True))
    check_point(data["series"][-1], day, ratio, phase, fixed, dynamic)


@pytest.mark.parametrize("row", reference_cases(), ids=lambda row: row["case"])
def test_load_boundary_in_summary_and_history(client, summary, row):
    for day, key in (("2026-11-13", "earlier"), (SESSION_DAY, "recent")):
        minutes = float(row[key])
        if minutes:
            client.post("/api/exercise", json={
                "on_date": day, "duration_min": minutes, "rpe": 1,
            }).raise_for_status()

    ratio = float(row["ratio"]) if row["ratio"] else None
    load = (float(row["acute"]), float(row["chronic"]), ratio, row["phase"])
    dynamic = tuple(int(row[field]) for field in FIELDS)
    check_day(summary(SESSION_DAY), SESSION_DAY, 78, load, FIXED, dynamic)
    # A historical point takes a different path from the selected day's last point.
    history = summary(NEXT_DAY, days=28)["series"]
    check_point(history[-3], SESSION_DAY, ratio, row["phase"], FIXED, dynamic)


def test_weight_correction_and_next_day_preserve_each_trend_point(client, summary, monkeypatch):
    client.post("/api/exercise", json={
        "on_date": SESSION_DAY, "duration_min": 60, "rpe": 7,
    }).raise_for_status()
    # The same session keeps all three dates in the high band.
    high = (420, 105, 4, "high")
    expected = {
        78: (FIXED, (3048, 156, 468)),
        80: ((2802, 128, 400), (3082, 160, 480)),
        82: ((2833, 131, 410), (3116, 164, 492)),
        84: ((2864, 134, 420), (3150, 168, 504)),
    }
    profile = client.get("/api/profile").json()
    check_day(summary(SESSION_DAY), SESSION_DAY, 78, high, *expected[78])
    for day, weight in ((EDIT_DAY, 80), (EDIT_DAY, 82), (NEXT_DAY, 84)):
        monkeypatch.setattr(main, "default_date", lambda day=day: day)
        response = client.put("/api/profile", json={
            **profile["current"], "version": profile["version"], "weight_kg": weight,
        })
        response.raise_for_status()
        profile = response.json()
        assert profile["effective_on"] == day
        check_day(summary(day), day, weight, high, *expected[weight])

    history = client.get("/api/profile").json()["history"]
    assert [(r["effective_from"], r["weight_kg"]) for r in history] == [
        (None, 78), (EDIT_DAY, 82), (NEXT_DAY, 84),
    ]
    for day, weight in ((SESSION_DAY, 78), (EDIT_DAY, 82), (NEXT_DAY, 84)):
        check_day(summary(day), day, weight, high, *expected[weight])

    series = summary(NEXT_DAY, days=28)["series"]
    assert len(series) == 28
    for offset, row in enumerate(series[:-3]):
        day = (date(2026, 11, 2) + timedelta(days=offset)).isoformat()
        check_point(row, day, None, "baseline", FIXED, FIXED)
    for row, day, weight in zip(series[-3:], (SESSION_DAY, EDIT_DAY, NEXT_DAY), (78, 82, 84), strict=True):
        check_point(row, day, 4, "high", *expected[weight])
