"""Reference values for the prototype's current daily target rules."""

import pytest

from domain.nutrition import bmr, targets, tdee


@pytest.mark.parametrize("sex, expected", [("male", 1788), ("female", 1622)])
def test_bmr(sex, expected):
    assert bmr(78, 178, 22, sex) == expected


@pytest.mark.parametrize("factor, expected", [(1.55, 2771), (1.725, 3084)])
def test_tdee(factor, expected):
    assert tdee(1788, factor) == expected


@pytest.mark.parametrize(
    "ratio, kcal, protein, carbs",
    [
        (None, 2771, 125, 390),
        (0.6, 2494, 125, 234),
        (0.8, 2494, 125, 234),
        (0.81, 2771, 125, 390),
        (1.0, 2771, 125, 390),
        (1.29, 2771, 125, 390),
        (1.3, 3048, 156, 468),
        (1.5, 3048, 156, 468),
    ],
)
def test_target_bands(ratio, kcal, protein, carbs):
    assert targets(78, 1788, 1.55, ratio) == {
        "energy_kcal": kcal,
        "protein_g": protein,
        "carb_g": carbs,
    }
