"""The lookup catalogue comes from the minimal data/seed.sql fixture."""

import pytest

from domain.resolver import parse_quantity, preview, resolve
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


@pytest.mark.parametrize("text,grams", [
    ("0.1g oats", 0.1), ("0.0001 kg oats", 0.1),
    ("100000 grams oats", 100000), ("100 KG oats", 100000),
])
def test_weight_bounds_are_inclusive_after_conversion(session, text, grams):
    assert parse_quantity(text) == (grams, "oats")
    item = resolve(session, text)
    assert (item["quantity_g"], item["portion_source"]) == (grams, "explicit")


@pytest.mark.parametrize("text", [
    "0g oats", "-2g oats", "0.099 grams oats", "0.00009 kg oats", "100000.01 g oats",
    "100.0001 kg oats", "0g chicken breast grilled", "999999999999999999kg oats",
])
def test_invalid_weight_never_becomes_a_suggested_or_default_serving(session, text):
    assert parse_quantity(text) == (None, text)
    result = preview(session, text)
    assert result["candidates"] == [] and not result["needs_confirmation"]
    assert result["entry"]["method"] == "unresolved"
    assert result["entry"]["quantity_g"] is None
    assert result["entry"]["kcal"] is None
    assert "100,000" in result["notice"]


@pytest.mark.parametrize("text", ["0 bowls of oats", "501 bowls of oats", "0.0001 cups of oats"])
def test_portion_conversion_cannot_bypass_weight_bounds(session, text):
    assert preview(session, text)["entry"]["method"] == "unresolved"


@pytest.mark.parametrize("name", ["egg whites", "egg rolls", "egg boiled"])
def test_egg_prefix_stays_in_the_food_name(session, name):
    rest = name.split()[1]
    session.add_all([
        Food(name=label.title(), name_norm=label, source="fixture", source_id=label,
             serving_label="1 egg", serving_g=50) for label in (name, rest)
    ])
    item = resolve(session, "3 " + name)
    assert (item["matched_key"], item["name"], item["quantity_g"]) == (name, name.title(), 150)


@pytest.mark.parametrize("article,name,label,grams", [
    ("an", "egg", "1 egg", 50), ("an", "apple", "1 medium", 150), ("a", "banana", "1 medium", 120),
])
def test_half_with_an_article_uses_the_food_reference(session, article, name, label, grams):
    session.add(Food(name=name.title(), name_norm=name, source="fixture", source_id=name,
                     serving_label=label, serving_g=grams))
    item = resolve(session, f"half {article} {name}")
    assert (item["matched_key"], item["quantity_g"]) == (name, grams / 2)


@pytest.mark.parametrize("raw,grams", [
    ("oats", 0), ("oats", 100001), ("0.1g oats", 0.099), ("100000g oats", 100000.01),
    ("0 bowls of oats", 75), ("501 bowls of oats", 50),
])
def test_manual_selection_checks_both_weights_before_rounding(session, raw, grams):
    from domain.resolver import ConfirmFood, log_food, select_entry

    selection = {"food_id": 3, "quantity_g": grams}
    with pytest.raises(ConfirmFood):
        select_entry(session, raw, **selection)
    with pytest.raises(ConfirmFood):
        log_food(session, 1, raw, "2026-12-27T12:00:00", **selection)
    assert not session.new
