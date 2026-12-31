"""Preview is read-only. Only a selected, compatible reference can reach a food log."""
import pytest
from fastapi.testclient import TestClient

from domain.resolver import norm
from main import app
from models import Food, FoodPortion

DAY = "2026-12-20"


@pytest.fixture
def banana(session):
    for i, name in enumerate(["Bananas, raw", "Bananas, ripe and slightly ripe, raw",
                              "Snacks, banana chips", "Pepper, banana, raw", "Bananas, dehydrated",
                              "Fish, tuna salad", "Fish, tuna, fresh, raw",
                              "Fish, tuna, light, canned in water, drained solids"]):
        session.add(Food(id=10+i, source="usda_sr", source_id=str(100+i),
                         name=name, name_norm=norm(name), kcal_100g=90))
    session.flush()
    session.add(FoodPortion(food_id=10, source="usda_sr", fdc_id="100", food_name="Bananas, raw",
                            version="test", portion_id="321", amount=1, measure_unit_id="9999",
                            measure_name="undetermined", portion_description="", modifier="medium (7 in)",
                            gram_weight=118, unit="medium"))
    session.commit()


def test_reference_must_belong_to_current_food_state_and_unit(client, banana, session, summary):
    data = {"raw_text": "1 medium banana", "on_date": DAY}
    first, other = client.post("/api/food/preview", json=data).json()["candidates"]
    assert first["quantity_g"] == 118 and other["quantity_g"] is None
    assert client.post("/api/food", json=data).status_code == 409
    decision = dict(data, food_id=10, quantity_g=118, portion_id=first["portion_id"])
    for change in (dict(food_id=11), dict(portion_id=None), dict(portion_id=42),
                   dict(raw_text="1 cup of banana"), dict(raw_text="118g banana")):
        assert client.post("/api/food", json={**decision, **change}).status_code == 409
    assert client.post("/api/food", json=dict(data, portion_id=1)).status_code == 422
    assert summary()["food_logs"] == []
    saved = client.post("/api/food", json=decision).json()
    assert saved["kcal"] == 106.2 and saved["confidence"] is None
    assert saved["evidence"]["weight_source"] == "USDA portion estimate"
    assert "FDC 100 · portion 321" in saved["portion_reference"]
    edited = client.post("/api/food", json=dict(decision, quantity_g=111)).json()
    assert edited["portion_source"] == "manual" and edited["portion_reference"] is None
    session.get(Food, 10).name = "Bananas, cooked"
    session.commit()
    assert client.post("/api/food", json=decision).status_code == 409
    history = summary()["food_logs"]
    assert len(history) == 2 and history[1]["portion_reference"] == saved["portion_reference"]


def test_short_name_filter_and_explicit_weight(client, banana, summary):
    for text, ids, weight in [("banana", [10, 11], None), ("120g banana", [10, 11], 120),
                              ("0.15 kg 1 medium banana", [10, 11], 150),
                              ("tuna", [16, 17], None), ("0.2kg tuna", [16, 17], 200),
                              ("1 can of tuna", [17], None)]:
        data = {"raw_text": text, "on_date": DAY}
        result = client.post("/api/food/preview", json=data).json()
        assert result["choose_food"] and result["needs_confirmation"]
        assert [x["food_id"] for x in result["candidates"]] == ids
        assert all(x["quantity_g"] == weight and "portion_id" not in x for x in result["candidates"])
        assert client.post("/api/food", json=data).status_code == 409
    assert summary()["food_logs"] == []
    item = client.post("/api/food", json=dict(data, food_id=17, quantity_g=82)).json()
    assert item["portion_source"] == "manual" and item["quantity_g"] == 82


def test_even_one_reference_requires_review_including_csv(client, banana, summary):
    text = "1 medium bananas raw"
    result = client.post("/api/food/preview", json={"raw_text": text}).json()
    assert result["needs_confirmation"] and len(result["candidates"]) == 1
    csv = f"import_id,date,type,food,duration_min,rpe\na1,{DAY},food,{text},,\n"
    report = client.post("/api/logs/csv/preview", json={"csv_text": csv}).json()
    assert report["errors"] and not summary()["food_logs"]


def test_catalogue_is_shared_but_reference_decision_is_private(client, banana, summary):
    data = {"raw_text": "1 medium banana", "on_date": DAY}
    item = client.post("/api/food/preview", json=data).json()["candidates"][0]
    with TestClient(app, base_url="https://testserver",
                    headers={"X-Requested-With": "XMLHttpRequest"}) as other:
        other.post("/api/auth/register", json={"email": "second@example.org",
                   "password": "other browser test user"}).raise_for_status()
        other.post("/api/auth/setup", json=dict(weight_kg=72, height_cm=170, age=25,
                   sex="female", activity_factor=1.55)).raise_for_status()
        other.post("/api/food", json=dict(data, food_id=item["food_id"], quantity_g=118,
                   portion_id=item["portion_id"])).raise_for_status()
        url = f"/api/summary?on_date={DAY}"
        saved, = other.get(url).json()["food_logs"]
        assert saved["portion_reference"] == item["portion_reference"]
        assert summary()["food_logs"] == []
        assert client.delete(f"/api/food/{saved['id']}").status_code == 404
        assert other.get(url).json()["food_logs"] == [saved]
