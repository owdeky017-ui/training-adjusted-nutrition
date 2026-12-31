from sqlalchemy import func, select

from domain.resolver import preview, resolve
from models import Food, FoodLog
from scripts.import_catalogue import import_rows


def test_repeated_batch_preserves_meals_and_rejects_bad_units(session):
    item = dict(code="001", name="Grain", brand="A", kcal="123", protein="5",
                fat="3", carb="19")
    batch = [item, dict(item, protein=""), dict(item, carb="nan"), dict(item, code="")]
    before = session.scalar(select(func.count()).select_from(FoodLog))
    assert import_rows(session, "off", batch) == dict(
        read=4, accepted=1, inserted=1, duplicates=0, missing_identity=1,
        missing_or_invalid=1, out_of_range=1)
    assert import_rows(session, "off", batch)["duplicates"] == 1
    assert session.scalar(select(Food.brand).where(Food.source_id == "001")) == "A"
    assert resolve(session, "Grain")["evidence"]["weight_source"] == "100 g fallback"
    assert session.scalar(select(func.count()).select_from(FoodLog)) == before


def test_imported_food_without_portion_metadata_needs_grams(session):
    rows = [dict(code=str(i), name=name, kcal=120, protein=5, carb=9, fat=2)
            for i, name in enumerate(["Tuna", "Banana"])]
    import_rows(session, "usda_foundation", rows)
    for text, name in [("1 can of tuna", "tuna"), ("1 medium banana", "banana")]:
        assert resolve(session, name)["portion_source"] == "fallback"
        result = preview(session, text)
        assert result["candidates"] == [] and result["entry"]["quantity_g"] is None
        assert "No usable weight for this portion" in result["notice"]
        assert resolve(session, f"120 g {name}")["quantity_g"] == 120


def test_short_name_without_a_reference_requires_total_grams(session):
    rows = [dict(code="01", name="Fish tuna canned in spring water", kcal=100, protein=20, carb=0, fat=2)]
    import_rows(session, "usda_sr", rows)
    result = preview(session, "1 can of tuna")
    choice, = result["candidates"]
    assert choice["quantity_g"] is None and result["needs_confirmation"]
    assert "more specific food name" in preview(session, "1 can of xyzzy")["notice"]
    assert "notice" not in preview(session, "unknownxyz")
