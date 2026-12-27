from sqlalchemy import func, select

from domain.resolver import resolve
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
