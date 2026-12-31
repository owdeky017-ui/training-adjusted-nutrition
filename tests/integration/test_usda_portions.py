"""Small dated CSV archives exercise the real join without shipping a catalogue."""
from zipfile import ZipFile

import pytest
from sqlalchemy import select

from domain.portions import classify, convert
from domain.resolver import ConfirmFood, preview, select_entry
from models import Food, FoodLog, FoodPortion
from scripts.import_catalogue import import_rows
from scripts.import_portions import import_portions


def archive(tmp_path, kind, date, name, rows):
    path = tmp_path / f"{kind}-{date}.zip"
    folder = f"FoodData_Central_{kind}_csv_{date}/"
    with ZipFile(path, "w") as z:
        z.writestr(folder + "food.csv", f'fdc_id,data_type,description\n11,{kind},"{name}"\n')
        z.writestr(folder + "measure_unit.csv",
                   "id,name\n9999,undetermined\n1000,cup\n1050,slice\n1019,can\n")
        z.writestr(folder + "food_portion.csv",
                   "id,fdc_id,amount,measure_unit_id,portion_description,modifier,gram_weight\n" + rows)
    return path


def add(session, name, source="usda_sr"):
    import_rows(session, source, [dict(code="11", name=name, kcal=90, protein=3, carb=9, fat=2)])
    return session.scalar(select(Food).where(Food.source == source, Food.source_id == "11"))


@pytest.mark.parametrize("unit", ["medium", "cup", "can", "slice"])
def test_each_unit_requires_its_own_reference_and_confirmation(session, tmp_path, unit):
    name = "Test food, canned, drained solids"
    food = add(session, name)
    text = f"1.5 {unit} test food canned drained solids"
    assert preview(session, text)["candidates"] == []
    path = archive(tmp_path, "sr_legacy_food", "2018-04", name,
                   f"1,11,2,9999,,{unit} (small),120\n2,11,1,9999,{unit},,150\n")
    before = session.execute(select(FoodLog.__table__)).all()
    assert import_portions(session, "usda_sr", path)["inserted"] == 2
    assert import_portions(session, "usda_sr", path)["duplicates"] == 2
    result = preview(session, text)
    assert result["choose_food"] and result["entry"]["quantity_g"] is None
    assert [r["quantity_g"] for r in result["candidates"]] == [90, 225]
    with pytest.raises(ConfirmFood):
        select_entry(session, text)
    with pytest.raises(ConfirmFood):
        select_entry(session, text, food.id, 90)
    first, second = result["candidates"]
    selected = select_entry(session, text, food.id, 90, portion_id=first["portion_id"])
    assert selected["portion_source"] == "usda_portion" and selected["kcal"] == 81
    assert "2018-04" in selected["portion_reference"]
    assert "portion 1" in selected["portion_reference"]
    assert "portion 2" in second["portion_reference"]
    assert not preview(session, "0 " + text.split(" ", 1)[1])["candidates"]
    assert not preview(session, "10000 " + text.split(" ", 1)[1])["candidates"]
    assert session.execute(select(FoodLog.__table__)).all() == before


def test_source_version_name_state_and_invalid_rows(session, tmp_path):
    name = "Fish, tuna, canned in water, drained solids"
    add(session, name)
    add(session, name, "usda_foundation")
    wrong = archive(tmp_path, "sr_legacy_food", "2018-04", "Fish, tuna, fresh",
                    "42,11,1,9999,,can,105\n")
    assert import_portions(session, "usda_sr", wrong)["identity_mismatch"] == 1
    with pytest.raises(ValueError, match="dated USDA"):
        import_portions(session, "usda_foundation", wrong)
    sr = archive(tmp_path, "sr_legacy_food", "2018-04", name, "42,11,1,9999,,can,165\n")
    assert import_portions(session, "usda_sr", sr)["inserted"] == 1
    for date in ("2024-01", "2025-04-24"):
        path = archive(tmp_path, "foundation_food", date, name,
                       "42,11,1,1019,,drained solids,107\n43,11,1,1019,,total can contents,142\n"
                       "44,11,0,1000,,,120\n45,11,1,1000,,,NaN\n46,11,Inf,1000,,,25\n"
                       "47,11,1,1000,,,-1\n48,11,,1000,,,12\n49,11,1,9999,,medium slice,10\n"
                       "50,11,1,1234,,can,110\n51,12,1,1000,,,30\n")
        counts = import_portions(session, "usda_foundation", path)
        assert counts["inserted"] == 4 and counts["invalid_number"] == 5
        assert counts["outside_catalogue"] == counts["state_conflict"] == 1
        assert counts["missing_measure"] == counts["undetermined_measure"] == 1
    found = preview(session, "1 can of tuna")["candidates"]
    assert [r["quantity_g"] for r in found] == [165, 107, 107]
    assert len({r["portion_reference"] for r in found}) == 3
    assert session.scalar(select(FoodPortion).where(FoodPortion.portion_id == "43")).rejection_reason == "state_conflict"


@pytest.mark.parametrize("value", [0, -1, float("inf"), float("nan")])
def test_bad_input_or_reference_is_never_divided(value):
    food = Food(id=1, name="Test", source="usda_sr", source_id="12")
    ref = FoodPortion(food_id=1, food_name="Test", source="usda_sr", fdc_id="12",
                      unit="cup", amount=1, gram_weight=125)
    assert convert(food, ref, value, "cup") is None
    ref.amount = value
    assert convert(food, ref, 1, "cup") is None


@pytest.mark.parametrize("measure_id,plural,unit", [
    ("1000", "cups", "cup"), ("1019", "cans", "can"), ("1050", "slices", "slice"),
])
def test_only_one_plural_suffix_is_allowed(measure_id, plural, unit):
    food = "Fish, tuna, canned, drained solids"
    assert classify(food, "9999", "undetermined", "", plural) == (unit, None)
    assert classify(food, "9999", "undetermined", "", plural + "s") == (None, "undetermined_measure")
    assert classify(food, measure_id, plural, "", "") == (unit, None)
    assert classify(food, measure_id, plural + "s", "", "") == (None, "unsupported_measure")


def test_undetermined_is_not_a_unit():
    assert classify("Apple", "9999", "undetermined", "cup", "slice") == (None, "ambiguous_measure")
    assert classify("Apple", "9999", "undetermined", "", "medium slice")[0] is None
    assert classify("Fish, tuna, canned", "1019", "can", "", "")[1] == "unverified_state"
