import pytest

from domain.deviation import deviation

TARGET = {"energy_kcal": 3000, "protein_g": 150, "carb_g": 400}


@pytest.mark.parametrize(
    "intake, expected",
    [
        ((2940, 156, 380), [(-60, -2, "on target"), (6, 4, "on target"), (-20, -5, "on target")]),
        ((2400, 90, 280), [(-600, -20, "under"), (-60, -40, "under"), (-120, -30, "under")]),
        ((3600, 180, 480), [(600, 20, "over"), (30, 20, "over"), (80, 20, "over")]),
        ((2970, 105, 480), [(-30, -1, "on target"), (-45, -30, "under"), (80, 20, "over")]),
    ],
    ids=["within-range", "below", "above", "mixed"],
)
def test_nutrient_differences(intake, expected):
    result = deviation(*intake, TARGET)
    for key, values in zip(TARGET, expected, strict=True):
        row = result[key]
        assert (row["diff"], row["pct"], row["status"]) == values, key


@pytest.mark.parametrize(
    "protein, status",
    [(134.9, "under"), (135, "on target"), (165, "on target"), (165.1, "over")],
)
def test_ten_percent_boundary(protein, status):
    assert deviation(3000, protein, 400, TARGET)["protein_g"]["status"] == status


@pytest.mark.parametrize("goal", [0, -1])
def test_rejects_non_positive_target(goal):
    with pytest.raises(ValueError, match="Target value must be positive"):
        deviation(3000, 150, 400, {**TARGET, "protein_g": goal})
