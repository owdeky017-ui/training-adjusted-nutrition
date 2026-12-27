"""The lookup catalogue comes from the minimal data/seed.sql fixture."""

import pytest

from domain.resolver import resolve
from models import Food


@pytest.mark.parametrize(
    "text, key, food_id, method, grams, source, protein",
    [
        ("200g chicken breast grilled", "chicken breast grilled", 1, "exact", 200, "explicit", 62),
        ("2 slices wholemeal bread", "wholemeal bread", 2, "alias", 76, "food_portion", 9.9),
        ("a bowl of porridge oats", "porridge oats", 3, "exact", 250, "portion", 27.5),
        ("bread whole wheat", "bread whole wheat", 2, "exact", 38, "serving", 4.9),
        ("wholemeal bread", "wholemeal bread", 2, "alias", 38, "serving", 4.9),
        ("0.2 KG chicken breast", "chicken breast", 1, "alias", 200, "explicit", 62),
    ],
    ids=["grams", "slices", "bowl", "default-serving", "alias-serving", "kilograms"],
)
def test_resolve(session, text, key, food_id, method, grams, source, protein):
    entry = resolve(session, text)
    assert entry["matched_key"] == key
    assert entry["food_id"] == food_id
    assert entry["name"] == session.get(Food, food_id).name
    assert entry["method"] == method
    assert entry["quantity_g"] == grams
    assert entry["portion_source"] == source
    assert entry["protein_g"] == protein
    assert entry["confidence"] is None


@pytest.mark.parametrize("text", ["protein shake", "", "-2g oats", "3 buckets of oats"])
def test_unresolved_food_has_no_estimated_nutrients(session, text):
    entry = resolve(session, text)
    assert entry["method"] == "unresolved"
    assert entry["confidence"] is None
    for field in ("name", "food_id", "quantity_g", "portion_source", "kcal", "protein_g", "carb_g", "fat_g"):
        assert entry[field] is None


def test_missing_serving_uses_100g(session):
    session.get(Food, 3).serving_g = None
    entry = resolve(session, "oats")
    assert entry["quantity_g"] == 100
    assert entry["portion_source"] == "fallback"


@pytest.mark.parametrize("text,label,reference,grams,source", [
    ("2 bowls of oats", "1 bowl", 180, 360, "food_portion"),
    ("half a cup of oats", "1 cup", 100, 50, "food_portion"),
    ("1.5 cups oats", "2 cups", 200, 150, "food_portion"),
    ("two TABLESPOONS of oats", "1 tbsp", 12, 24, "food_portion"),
    ("2 servings of oats", "1 serving", 40, 80, "food_portion"),
    ("2 pots of oats", "1 pot", 125, 250, "food_portion"),
    ("1 cup of oats", "1 bowl", 180, 240, "portion"),
    ("1 cup of oats", None, 100, 240, "portion"),
    ("1 cup of oats", "0 cup", 100, 240, "portion"),
    ("1 cup of oats", "1 cup", None, 240, "portion"),
    ("oats", "1 cup", 100, 100, "serving"),
    ("150g oats", "1 cup", 100, 150, "explicit"),
])
def test_portion_uses_only_a_compatible_reference(session, text, label, reference, grams, source):
    oats = session.get(Food, 3)
    oats.serving_g, oats.serving_label = reference, label
    result = resolve(session, text)
    assert (result["quantity_g"], result["portion_source"]) == (grams, source)


@pytest.mark.parametrize("source", ["usda_sr", "usda_foundation"])
def test_legacy_usda_basis_is_not_a_serving(session, source):
    food = session.get(Food, 3)
    food.source, food.serving_g, food.serving_label = source, 100, "100 g"
    assert resolve(session, "oats")["portion_source"] == "fallback"
    assert resolve(session, "100 g oats")["portion_source"] == "explicit"
    food.serving_label = "1 cup"
    assert resolve(session, "oats")["portion_source"] == "serving"


def test_unknown_container_weight_does_not_use_an_unrelated_serving(session):
    assert resolve(session, "2 cans of oats")["method"] == "unresolved"
