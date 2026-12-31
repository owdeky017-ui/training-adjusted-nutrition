"""Compare the production calculation with the Stage 4.1 hand calculations."""

import csv
from pathlib import Path

import pytest

from domain.nutrition import bmr, targets, tdee


REFERENCE = Path(__file__).resolve().parents[2] / "docs" / "nutrition-hand-checks.csv"


def hand_examples():
    with REFERENCE.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    assert [row["case"] for row in rows] == ["A", "B", "C", "D"]
    return rows


@pytest.mark.parametrize("row", hand_examples(), ids=lambda row: row["case"])
def test_hand_calculation(row):
    weight = float(row["weight_kg"])
    activity = float(row["activity_factor"])
    resting = bmr(weight, float(row["height_cm"]), int(row["age_years"]), row["sex"])

    assert resting == int(row["resting_kcal"])
    assert tdee(resting, activity) == int(row["fixed_kcal"])
    for mode, ratio in (("fixed", None), ("dynamic", float(row["reported_ratio"]))):
        assert targets(weight, resting, activity, ratio) == {
            "energy_kcal": int(row[f"{mode}_kcal"]),
            "protein_g": int(row[f"{mode}_protein_g"]),
            "carb_g": int(row[f"{mode}_carb_g"]),
        }
