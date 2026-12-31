import pytest

from models import Food


@pytest.mark.parametrize("field,label", [("food_id", "food selection"), ("portion_id", "portion selection")])
@pytest.mark.parametrize("value", [True, "1", 1.0, 0, 2_147_483_648])
def test_selection_ids_require_positive_integers(client, summary, field, label, value):
    data = {"raw_text": "100g chicken breast", "food_id": 1, "quantity_g": 100, "on_date": "2026-12-20"}
    before = summary()["food_logs"]
    response = client.post("/api/food", json={**data, field: value})
    assert response.status_code == 422
    assert response.json() == {"fields": [field], "detail": f"Check {label} and try again."}
    assert summary()["food_logs"] == before


def test_food_selection_id_limit(client):
    data = {"raw_text": "100g oats", "quantity_g": 100}
    # An in-range ID still needs to refer to an actual catalogue row.
    assert client.post("/api/food", json={**data, "food_id": 2_147_483_647}).status_code == 409
    for food_id in (2_147_483_648, 2**64):
        response = client.post("/api/food", json={**data, "food_id": food_id})
        assert response.status_code == 422
        assert response.json()["fields"] == ["food_id"]


@pytest.mark.parametrize("grams", ["NaN", "Infinity", "-Infinity"])
def test_food_weight_must_be_finite(client, grams):
    data = {"raw_text": "100g chicken breast", "food_id": 1, "quantity_g": grams}
    response = client.post("/api/food", json=data)
    assert response.status_code == 422
    assert response.json()["fields"] == ["quantity_g"]


def test_same_name_requires_confirmation_before_saving(client, session, summary):
    session.add(Food(name="Porridge oats", name_norm="porridge oats", source="fixture",
                     source_id="duplicate", brand="Second", kcal_100g=370,
                     protein_100g=12, carb_100g=61, fat_100g=6))
    session.commit()
    before = summary()
    payload = {"raw_text": "200g porridge oats", "on_date": "2026-12-20"}
    assert client.post("/api/food", json=payload).status_code == 409
    preview = client.post("/api/food/preview", json=payload)
    preview.raise_for_status()
    choices = preview.json()["candidates"]
    assert len(choices) == 2
    assert summary() == before
    selected = next(c for c in choices if c["brand"] == "Second")
    saved = client.post("/api/food", json={**payload, "food_id": selected["food_id"],
                                           "quantity_g": 125})
    assert saved.json()["protein_g"] == 15
    assert len(summary()["food_logs"]) == 1


def test_typo_requires_review_and_candidate_membership(client, summary):
    data = {"raw_text": "100g chiken breast", "on_date": "2026-12-20"}
    before = summary()
    result = client.post("/api/food/preview", json=data).json()
    assert result["needs_confirmation"]
    assert result["candidates"][0]["food_id"] == 1
    assert client.post("/api/food", json={**data, "food_id": 3, "quantity_g": 100}).status_code == 409
    assert client.post("/api/food", json={**data, "food_id": 1}).status_code == 422
    assert summary() == before
    kept = client.post("/api/food", json={**data, "unresolved": True}).json()
    assert kept["food_id"] is None and kept["confidence"] is None
    assert summary()["today"]["incomplete_food_count"] == 1
