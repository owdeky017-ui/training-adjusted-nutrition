"""The log explains decisions without treating a record as a measured probability."""
import pytest
from sqlalchemy import select

from models import Food, FoodLog

DAY = "2026-12-20"


@pytest.mark.parametrize("text,source,label", [
    ("200g chicken breast", "explicit", "Entered weight"),
    ("two slices wholemeal bread", "portion", "Portion estimate"),
    ("porridge oats", "serving", "Default serving"),
])
def test_evidence_survives_reload(client, session, summary, text, source, label):
    result = client.post("/api/food", json={"raw_text": text, "on_date": DAY}).json()
    saved, = summary()["food_logs"]
    assert saved["portion_source"] == result["portion_source"] == source
    assert saved["evidence"]["weight_source"] == label
    assert saved["evidence"]["missing"] == []
    db_row = session.scalar(select(FoodLog).where(FoodLog.id == saved["id"]))
    assert db_row.portion_source == source and db_row.confidence is None


def test_zero_is_data_and_missing_values_are_named(client, session, summary):
    food = session.get(Food, 3)
    food.serving_g = None
    food.protein_100g = None
    food.fat_100g = 0
    session.commit()
    data = {"raw_text": "oats", "on_date": DAY}
    preview = client.post("/api/food/preview", json=data).json()["entry"]
    assert preview["evidence"]["weight_source"] == "100 g fallback"
    client.post("/api/food", json=data).raise_for_status()
    food.serving_g = 40
    food.protein_100g = 20
    session.commit()
    saved, = summary()["food_logs"]
    assert saved["quantity_g"] == 100
    assert saved["fat_g"] == 0
    assert saved["evidence"] == preview["evidence"] == {
        "identification": "Alias", "weight_source": "100 g fallback",
        "available": 3, "total": 4, "missing": ["protein"],
    }


def test_confirmation_does_not_turn_estimated_grams_into_a_measurement(client, summary):
    data = {"raw_text": "a bowl of chiken breast", "on_date": DAY}
    choice = client.post("/api/food/preview", json=data).json()["candidates"][0]
    assert choice["evidence"]["identification"] == "Similar name"
    data.update(food_id=choice["food_id"], quantity_g=choice["quantity_g"])
    client.post("/api/food", json=data).raise_for_status()
    saved, = summary()["food_logs"]
    assert saved["evidence"]["identification"] == "User confirmed"
    assert saved["evidence"]["weight_source"] == "Portion estimate"


def test_csv_records_the_original_source(client, summary):
    csv = {"csv_text": "import_id,date,type,food,duration_min,rpe\na1,2026-12-20,food,0.2 kg chicken breast,,\n"}
    client.post("/api/logs/csv", json=csv).raise_for_status()
    saved, = summary()["food_logs"]
    assert saved["portion_source"] == "explicit"
    assert saved["evidence"]["identification"] == "Alias"
    assert saved["confidence"] is None


def test_historical_weight_and_score_are_not_reinterpreted(summary, session):
    old = summary("2026-11-07")["food_logs"]
    assert len(old) == 3
    for entry in old:
        assert entry["evidence"]["weight_source"] == "Not recorded"
        assert entry["confidence"] is None
        assert session.get(FoodLog, entry["id"]).confidence is not None
