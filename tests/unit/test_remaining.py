import pytest

from domain.deviation import deviation

TARGET = {"energy_kcal": 2800, "protein_g": 150, "carb_g": 350}


def test_remaining_in_original_units():
    result = deviation(1800, 100, 200, TARGET)
    assert {k: v["remaining"] for k, v in result.items()} == {
        "energy_kcal": 1000, "protein_g": 50, "carb_g": 150,
    }


@pytest.mark.parametrize("amount", [150, 155, 190])
def test_at_or_above_target(amount):
    row = deviation(1800, amount, 200, TARGET)["protein_g"]
    assert row["remaining"] == 0
    assert row["diff"] == amount - 150


def test_within_tolerance_can_still_have_remaining_protein():
    row = deviation(1800, 142.2, 200, TARGET)["protein_g"]
    assert row["status"] == "on target"
    assert row["remaining"] == 7.8
