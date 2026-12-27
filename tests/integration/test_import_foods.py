"""Run the importer with local responses and no USDA network access."""

import json
from io import BytesIO
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import select

import database
from models import Food
from scripts import import_foods, seed_demo


@pytest.fixture
def sample_page(monkeypatch):
    record = {
        "description": "Fixture oats",
        "fdcId": 987654,
        "foodNutrients": [
            {"nutrientNumber": "208", "unitName": "kJ", "value": 500},
            {"nutrientNumber": "208", "unitName": "kcal", "value": 120},
            {"nutrientNumber": "203", "unitName": "g", "value": 10},
            {"nutrientNumber": "204", "unitName": "g", "value": 4},
            {"nutrientNumber": "205", "unitName": "g", "value": 11},
        ],
    }
    calls = []

    def fake_open(request, timeout):
        params = parse_qs(urlparse(request.full_url).query)
        calls.append(params["dataType"][0])
        body = {"foods": [record, {"description": "Incomplete"}]}
        return BytesIO(json.dumps(body).encode("utf-8"))

    monkeypatch.setenv("USDA_API_KEY", "fixture")
    monkeypatch.setattr(import_foods, "urlopen", fake_open)
    return calls


def test_importer_uses_selected_database(seeded_db, sample_page, monkeypatch, capsys):
    seed_demo.main()
    original = seeded_db.read_bytes()
    monkeypatch.setenv("FYP_DB_ENV", "demo")
    import_foods.import_foods()
    assert sample_page == ["Foundation", "SR Legacy"]
    assert "inserted=2, skipped_incomplete=2, total_foods=20" in capsys.readouterr().out
    assert seeded_db.read_bytes() == original


def test_duplicate_import_preserves_one_record_per_source(seeded_db, sample_page):
    import_foods.import_foods()
    import_foods.import_foods()
    with database.SessionLocal() as db:
        records = db.scalars(select(Food).where(Food.source_id == "987654")).all()
        assert sorted(row.source for row in records) == ["usda_foundation", "usda_sr"]
        assert all(row.kcal_100g == 120 for row in records)
        assert all(row.serving_g is None and row.serving_label is None for row in records)


def test_second_source_network_error_rolls_back_first_source(seeded_db, sample_page, monkeypatch, capsys):
    first_response = import_foods.urlopen

    def disconnect_after_first_page(request, timeout):
        if sample_page:
            raise URLError("simulated disconnect")
        return first_response(request, timeout)

    monkeypatch.setattr(import_foods, "urlopen", disconnect_after_first_page)
    import_foods.main()
    assert sample_page == ["Foundation"]
    assert "Network error: simulated disconnect" in capsys.readouterr().out
    with database.SessionLocal() as db:
        assert db.scalar(select(Food).where(Food.source_id == "987654")) is None
