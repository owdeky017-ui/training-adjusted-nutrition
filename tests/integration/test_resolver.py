"""The lookup catalogue comes from the minimal data/seed.sql fixture."""

import pytest

from domain.resolver import resolve
from models import Food


@pytest.mark.parametrize(
    "text, key, food_id, method, grams, source, protein, confidence",
    [
        ("200g chicken breast grilled", "chicken breast grilled", 1, "exact", 200, "explicit", 62, 0.95),
        ("2 slices wholemeal bread", "wholemeal bread", 2, "alias", 76, "portion", 9.9, 0.62),
        ("a bowl of porridge oats", "porridge oats", 3, "exact", 250, "portion", 27.5, 0.70),
        ("bread whole wheat", "bread whole wheat", 2, "exact", 38, "serving", 4.9, 0.85),
        ("wholemeal bread", "wholemeal bread", 2, "alias", 38, "serving", 4.9, 0.75),
        ("0.2 KG chicken breast", "chicken breast", 1, "alias", 200, "explicit", 62, 0.88),
    ],
    ids=["grams", "slices", "bowl", "default-serving", "alias-serving", "kilograms"],
)
def test_resolve(session, text, key, food_id, method, grams, source, protein, confidence):
    entry = resolve(session, text)
    assert entry["matched_key"] == key
    assert entry["food_id"] == food_id
    assert entry["name"] == session.get(Food, food_id).name
    assert entry["method"] == method
    assert entry["quantity_g"] == grams
    assert entry["portion_source"] == source
    assert entry["protein_g"] == protein
    assert entry["confidence"] == confidence


@pytest.mark.parametrize("text", ["protein shake", "", "-2g oats", "3 buckets of oats"])
def test_unresolved_food_has_no_estimated_nutrients(session, text):
    entry = resolve(session, text)
    assert entry["method"] == "unresolved"
    assert entry["confidence"] == 0
    for field in ("name", "food_id", "quantity_g", "portion_source", "kcal", "protein_g", "carb_g", "fat_g"):
        assert entry[field] is None


def test_missing_serving_uses_100g(session):
    session.get(Food, 3).serving_g = None
    assert resolve(session, "oats")["quantity_g"] == 100
