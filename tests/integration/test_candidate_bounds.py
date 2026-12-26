"""Direct results are bounded. Length pruning must not alter fuzzy winners."""
import pytest
from rapidfuzz import fuzz, process
from sqlalchemy import select

from domain import resolver
from models import Food, FoodAlias


def test_name_and_alias_limit_preserve_id_order(session):
    for i in range(25):
        session.add(Food(id=10+i, source="fixture", source_id=str(i),
                         name="Greek yogurt", name_norm="greek yogurt", brand=f"Brand {i}"))
    session.flush()
    session.add_all(FoodAlias(food_id=i, alias_norm="yoghurt") for i in range(10, 35))
    session.flush()
    for key in ["greek yogurt", "yoghurt"]:
        report = resolver.preview(session, key)
        assert report["needs_confirmation"]
        assert [row["food_id"] for row in report["candidates"]] == list(range(10, 30))
        assert resolver.select_entry(session, key, food_id=29, quantity_g=150)["food_id"] == 29


@pytest.mark.parametrize("size", [4, 12, 39, 61, 120])
def test_filtered_labels_keep_original_ranking(session, monkeypatch, size):
    key = "a" * size
    # Sizes 39 and 61 hit the exact 78% boundary in opposite directions.
    lower = (size * 78 + 121) // 122
    upper = size * 122 // 78
    lengths = [lower-1, lower, upper, upper+1, size-1, size+1]
    for i, length in enumerate(lengths):
        label = "a" * length
        session.add(Food(id=10+i, source="fixture", source_id=str(i),
                         name=label, name_norm=label if i % 2 == 0 else "other"))
    session.flush()
    for i, length in enumerate(lengths):
        if i % 2:
            session.add(FoodAlias(food_id=10+i, alias_norm="a" * length))
    session.flush()
    all_labels = select(Food.id, Food.name_norm).union_all(
        select(FoodAlias.food_id, FoodAlias.alias_norm))
    names = session.execute(all_labels.order_by("id")).all()
    original = process.extract
    ranked = original(key, [name for _, name in names], scorer=fuzz.ratio,
                      score_cutoff=78, limit=9)
    expected = list(dict.fromkeys(names[index][0] for _, _, index in ranked))[:3]
    received = []

    def record(query, choices, **kwargs):
        received.extend(choices)
        return original(query, choices, **kwargs)

    monkeypatch.setattr(resolver.process, "extract", record)
    actual = resolver.preview(session, key)["candidates"]
    assert [item["food_id"] for item in actual] == expected
    assert "a" * lower in received and "a" * upper in received
    assert all(lower <= len(name) <= upper for name in received)
