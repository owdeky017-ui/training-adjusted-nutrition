"""The log explains decisions without treating a record as a measured probability."""
import pytest
from sqlalchemy import select

from models import Food, FoodLog

DAY = "2026-12-20"


@pytest.mark.parametrize("text,source,label", [
    ("200g chicken breast", "explicit", "Entered weight"),
    ("two slices wholemeal bread", "food_portion", "Food-specific portion"),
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
        "available": 3, "total": 4, "missing": ["protein"], "missing_targets": ["protein"],
    }
    assert summary()["today"]["incomplete_food_count"] == 1


def test_fat_only_gap_does_not_invalidate_targets(client, session, summary):
    session.get(Food, 3).fat_100g = None
    session.commit()
    client.post("/api/food", json={"raw_text": "oats", "on_date": DAY}).raise_for_status()
    data = summary()
    saved, = data["food_logs"]
    assert saved["evidence"]["missing"] == ["fat"]
    assert saved["evidence"]["missing_targets"] == []
    assert data["today"]["incomplete_food_count"] == 0
    assert data["series"][-1]["incomplete_food_count"] == 0


def test_portion_depends_on_selected_food_and_preserves_edits(client, session, summary):
    oats = session.get(Food, 3)
    oats.serving_g, oats.serving_label = 100, "1 cup"
    session.add(Food(name=oats.name, name_norm=oats.name_norm, source="fixture",
                     source_id="another", serving_g=130, serving_label="1 cup", kcal_100g=200))
    session.commit()
    payload = {"raw_text": "two cups of porridge oats", "on_date": DAY}
    preview = client.post("/api/food/preview", json=payload).json()
    assert preview["needs_confirmation"]
    assert [item["quantity_g"] for item in preview["candidates"]] == [200, 260]
    assert summary()["food_logs"] == []
    payload.update(food_id=preview["candidates"][1]["food_id"], quantity_g=260)
    client.post("/api/food", json=payload).raise_for_status()
    saved, = summary()["food_logs"]
    assert (saved["kcal"], saved["portion_source"]) == (520, "food_portion")
    response = client.post("/api/food", json={**payload, "quantity_g": 175}).json()
    assert (response["kcal"], response["portion_source"]) == (350, "manual")


def test_csv_uses_food_specific_portions(client, session, summary):
    oats = session.get(Food, 3)
    oats.serving_g, oats.serving_label = 100, "1 cup"
    session.commit()
    text = "import_id,date,type,food,duration_min,rpe\na1,2026-12-20,food,2 cups of oats,,\n"
    client.post("/api/logs/csv", json={"csv_text": text}).raise_for_status()
    saved, = summary()["food_logs"]
    assert (saved["quantity_g"], saved["portion_source"]) == (200, "food_portion")


def test_unsupported_container_cannot_be_confirmed_as_a_default(client, summary):
    data = {"raw_text": "2 cans of oats", "on_date": DAY}
    preview = client.post("/api/food/preview", json=data).json()
    assert preview["candidates"] == [] and preview["entry"]["method"] == "unresolved"
    assert "portion" in preview["notice"]
    response = client.post("/api/food", json={**data, "food_id": 3, "quantity_g": 40})
    assert response.status_code == 409
    assert summary()["food_logs"] == []


def test_invalid_weight_stays_unresolved_in_direct_and_csv_writes(client, summary):
    payload = {"raw_text": "0g chicken breast grilled", "on_date": DAY}
    assert client.post("/api/food", json={**payload, "food_id": 1, "quantity_g": 100}).status_code == 409
    assert summary()["food_logs"] == []
    client.post("/api/food", json=payload).raise_for_status()
    text = "import_id,date,type,food,duration_min,rpe\na1,2026-12-20,food,101 kg oats,,\n"
    client.post("/api/logs/csv", json={"csv_text": text}).raise_for_status()
    data = summary()
    assert data["today"]["incomplete_food_count"] == 2
    assert {row["raw_text"] for row in data["food_logs"]} == {payload["raw_text"], "101 kg oats"}
    for row in data["food_logs"]:
        assert row["method"] == "unresolved" and row["quantity_g"] is None and row["kcal"] is None
        assert row["portion_reference"] is None


@pytest.mark.parametrize("grams,source,saved_grams", [
    (40.04, "serving", 40), (39.96, "serving", 40), (40.06, "manual", 40.1),
])
def test_confirmation_compares_both_weights_at_display_precision(client, summary, grams, source, saved_grams):
    data = {"raw_text": "oats", "on_date": DAY, "food_id": 3, "quantity_g": grams}
    client.post("/api/food", json=data).raise_for_status()
    saved, = summary()["food_logs"]
    assert (saved["portion_source"], saved["quantity_g"]) == (source, saved_grams)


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


@pytest.mark.parametrize("text,name,label,weight,total", [
    ("2 bananas", "bananas", "1 medium", 120, 240),
    ("2 apples", "apples", "1 medium", 150, 300),
    ("2 eggs", "eggs", "1 egg", 50, 100),
    ("two eggs", "eggs", "2 eggs", 100, 100),
    ("half a banana", "banana", "1 medium", 120, 60),
    ("2 chicken breasts", "chicken breasts", "1 breast", 120, 240),
])
def test_count_uses_item_reference_in_preview_save_and_csv(
        client, session, summary, text, name, label, weight, total):
    session.add(Food(name=name.title(), name_norm=name, source="fixture", source_id="count",
                     serving_label=label, serving_g=weight, kcal_100g=80))
    session.commit()
    data = {"raw_text": text, "on_date": DAY}
    preview = client.post("/api/food/preview", json=data).json()
    assert not preview["needs_confirmation"]
    assert preview["entry"]["quantity_g"] == total
    result = client.post("/api/food", json=data).json()
    assert result["evidence"]["weight_source"] == "Estimated by item count"
    csv = f"import_id,date,type,food,duration_min,rpe\na1,{DAY},food,{text},,\n"
    client.post("/api/logs/csv", json={"csv_text": csv}).raise_for_status()
    rows = summary()["food_logs"]
    assert len(rows) == 2
    for row in rows:
        assert (row["quantity_g"], row["kcal"], row["portion_source"]) == (total, total * 0.8, "item_count")


@pytest.mark.parametrize("label,grams", [("1 serving", 40), ("1 bowl", 180), ("100 g", 100),
                                         (None, None), ("1 medium", None)])
def test_bare_count_without_a_unit_reference_requires_total_grams(client, session, summary, label, grams):
    food = session.get(Food, 3)
    food.serving_label, food.serving_g = label, grams
    session.commit()
    data = {"raw_text": "2 oats", "on_date": DAY}
    preview = client.post("/api/food/preview", json=data).json()
    assert preview["needs_confirmation"] and preview["entry"]["food_id"] is None
    candidate, = preview["candidates"]
    assert candidate["quantity_g"] is None and candidate["kcal"] is None
    assert client.post("/api/food", json=data).status_code == 409
    csv = f"import_id,date,type,food,duration_min,rpe\na1,{DAY},food,2 oats,,\n"
    report = client.post("/api/logs/csv/preview", json={"csv_text": csv}).json()
    assert "grams" in report["errors"][0]["message"]
    assert not summary()["food_logs"]
    client.post("/api/food", json={**data, "food_id": 3, "quantity_g": 65}).raise_for_status()
    saved, = summary()["food_logs"]
    assert (saved["quantity_g"], saved["portion_source"]) == (65, "manual")


@pytest.mark.parametrize("text,key", [("2% milk", "2 milk"), ("7 Up", "7 up")])
def test_numeric_product_names_keep_their_full_key(session, text, key):
    from domain.resolver import preview

    session.add(Food(name=text, name_norm=key, source="fixture", source_id="numeric",
                     serving_label="1 glass", serving_g=200))
    item = preview(session, text)["entry"]
    assert (item["name"], item["quantity_g"]) == (text, 200)


@pytest.mark.parametrize("text", ["0 eggs", "-2 eggs", "2001 eggs"])
def test_invalid_item_count_cannot_fall_back_to_one_egg(client, session, text):
    session.add(Food(name="Eggs", name_norm="eggs", source="fixture", source_id="egg",
                     serving_label="1 egg", serving_g=50))
    session.commit()
    preview = client.post("/api/food/preview", json={"raw_text": text}).json()
    assert not preview["candidates"] and not preview["entry"]["food_id"]
