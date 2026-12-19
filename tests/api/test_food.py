import pytest

from models import Food

DAY = "2026-12-20"


def test_food_add_delete_and_date_isolation(client, summary):
    before = summary(DAY)
    response = client.post("/api/food", json={"raw_text": "200g chicken breast", "on_date": DAY})
    assert response.status_code == 200
    assert response.json()["protein_g"] == 62

    data = summary(DAY)
    after = data["today"]
    assert after["deviation"]["protein_g"]["remaining"] == before["today"]["dynamic_targets"]["protein_g"] - 62
    assert after["incomplete_food_count"] == 0
    assert summary("2026-12-21")["food_logs"] == []

    log_id = data["food_logs"][0]["id"]
    deleted = client.delete(f"/api/food/{log_id}")
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": log_id}
    assert summary(DAY) == before
    assert client.delete(f"/api/food/{log_id}").status_code == 404


@pytest.mark.parametrize("blank", ["   ", "\t\r\n", "\u3000\u00a0"], ids=["spaces", "tabs", "unicode"])
def test_whitespace_only_food_is_rejected_without_writing(client, summary, blank):
    before = summary(DAY)
    response = client.post("/api/food", json={"raw_text": blank, "on_date": DAY})
    assert response.status_code == 422
    assert summary(DAY) == before


def test_food_length_is_checked_after_trimming(client, summary):
    text = "unknown  item".ljust(120, "x")
    response = client.post("/api/food", json={"raw_text": f"  {text}\t", "on_date": DAY})
    assert response.status_code == 200
    assert response.json()["method"] == "unresolved"
    assert response.json()["raw_text"] == text
    entry, = summary(DAY)["food_logs"]
    assert entry["raw_text"] == text


def test_unknown_food_stays_visible_without_changing_totals(client, summary):
    before = summary(DAY)
    response = client.post("/api/food", json={"raw_text": "unknownxyz", "on_date": DAY})
    assert response.status_code == 200
    assert response.json()["method"] == "unresolved"

    data = summary(DAY)
    assert data["today"]["incomplete_food_count"] == 1
    assert data["today"]["deviation"] == before["today"]["deviation"]
    entry, = data["food_logs"]
    assert entry["raw_text"] == "unknownxyz"
    assert entry["kcal"] is None
    assert client.delete(f"/api/food/{entry['id']}").status_code == 200
    assert summary(DAY) == before


def test_incomplete_food_values_stay_unknown(client, summary, session):
    session.get(Food, 1).protein_100g = None
    session.commit()
    response = client.post("/api/food", json={"raw_text": "200g chicken breast", "on_date": DAY})
    assert response.status_code == 200
    entry = response.json()
    assert entry["protein_g"] is None
    assert entry["kcal"] == 330
    assert summary(DAY)["today"]["incomplete_food_count"] == 1


@pytest.mark.parametrize(
    "payload, status",
    [
        ({"raw_text": ""}, 422),
        ({"raw_text": "x" * 121}, 422),
        ({"raw_text": "oats", "on_date": "2026-02-30"}, 400),
    ],
)
def test_invalid_food_request(client, payload, status):
    assert client.post("/api/food", json=payload).status_code == status
