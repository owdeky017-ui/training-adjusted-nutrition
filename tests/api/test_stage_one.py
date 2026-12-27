"""Regression cases for the two web entry points and the resolver review."""
import pytest

import main
from domain import resolver
from models import Food


def test_context_and_root_choose_the_requested_ui(browser, monkeypatch):
    context = browser.get("/api/context").json()
    assert context == {"account": None, "demo": False, "default_date": main.default_date()}
    monkeypatch.setattr(main, "REACT_READY", True)
    response = browser.get("/?on_date=20261121", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/ui/?on_date=2026-11-21"
    monkeypatch.setattr(main, "REACT_READY", False)
    assert browser.get("/").url.path == "/login"


def test_context_changes_and_validation_omits_raw_values(client):
    account = client.get("/api/context").json()["account"]
    assert account["id"] == 1 and account["profile_ready"]
    result = client.post("/api/exercise", json={"duration_min": "private value", "rpe": 12})
    assert result.status_code == 422
    assert result.json()["fields"] == ["duration_min", "rpe"]
    assert "private value" not in result.text
    client.post("/api/auth/logout").raise_for_status()
    assert client.get("/api/context").json()["account"] is None


@pytest.mark.parametrize("text,method,weight", [
    ("200g chicken breast grilled", "exact", "explicit"),
    ("200g chicken breast", "alias", "explicit"),
    ("2 slices wholemeal bread", "alias", "food_portion"),
])
def test_automatic_entry_preserves_resolution(client, summary, text, method, weight):
    data = {"raw_text": text, "on_date": "2026-12-20"}
    result = client.post("/api/food/preview", json=data).json()
    assert not result["needs_confirmation"]
    assert client.post("/api/food", json=data).json() == result["entry"]
    saved, = summary()["food_logs"]
    assert (saved["method"], saved["portion_source"]) == (method, weight)
    assert saved["confidence"] is None
    assert saved["evidence"] == result["entry"]["evidence"]
    assert saved["evidence"]["available"] == 4


def forbid_ranking(*args, **kwargs):
    pytest.fail("unexpected full-catalogue ranking")


def test_confirm_does_not_repeat_fuzzy_search(client, monkeypatch):
    data = {"raw_text": "100g chiken breast"}
    result = client.post("/api/food/preview", json=data).json()
    monkeypatch.setattr(resolver.process, "extract", forbid_ranking)
    selected = client.post("/api/food", json={**data, "quantity_g": 125,
        "food_id": result["candidates"][0]["food_id"]}).json()
    assert selected["method"] == "confirmed" and selected["confidence"] is None
    assert selected["quantity_g"] == 125
    assert selected["portion_source"] == "manual"
    unknown = client.post("/api/food", json={**data, "unresolved": True}).json()
    assert unknown["brand"] is None
    assert unknown["matched_key"] == result["entry"]["matched_key"] == "chiken breast"


def test_all_duplicate_brands_are_selectable_and_block_csv(client, session):
    for i in range(5):
        session.add(Food(name="Cereal", name_norm="cereal", brand=f"Brand {i}",
                         source="fixture", source_id=str(i), kcal_100g=300+i))
    session.commit()
    data = {"raw_text": "100g cereal"}
    result = client.post("/api/food/preview", json=data).json()
    assert len(result["candidates"]) == 5 and result["needs_confirmation"]
    last = result["candidates"][-1]
    assert client.post("/api/food", json={**data, "food_id": last["food_id"],
                                          "quantity_g": 100}).json()["brand"] == "Brand 4"
    csv = {"csv_text": "import_id,date,type,food,duration_min,rpe\na1,2026-12-20,food,cereal,,\n"}
    assert client.post("/api/logs/csv/preview", json=csv).json()["errors"][0]["line"] == 2
    assert client.post("/api/logs/csv", json=csv).status_code == 409


def test_large_csv_keeps_typos_unresolved_without_fuzzy_ranking(client, monkeypatch):
    monkeypatch.setattr(resolver.process, "extract", forbid_ranking)
    csv = {"csv_text": "import_id,date,type,food,duration_min,rpe\n" + "".join(
        f"item-{i},2026-12-20,food,100g chiken breast,,\n" for i in range(500))}
    report = client.post("/api/logs/csv/preview", json=csv).json()
    assert not report["errors"] and len(report["rows"]) == 500
    assert all(row["unresolved"] for row in report["rows"])
    assert client.post("/api/logs/csv", json=csv).json() == {"imported": 500}
