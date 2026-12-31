import csv
import io

from fastapi.testclient import TestClient

import log_csv
from main import app

HEADER = "import_id,date,type,food,duration_min,rpe\n"
BASE = "/api/logs/csv"


def test_csv_mapping_preserves_a_resolver_reference(monkeypatch, session):
    # CSV currently rejects choices. Exercise the mapping with a synthetic resolver result only.
    item = log_csv.select_entry(session, "100g oats", fuzzy=False)
    item.update(portion_source="usda_portion", portion_reference="test release · test portion")
    monkeypatch.setattr(log_csv, "select_entry", lambda db, text, fuzzy: item)
    row = dict(date="2026-12-20", type="food", food="100g oats", duration_min="", rpe="")
    record = log_csv.parse_row(row, 1, session)
    assert record.portion_reference == item["portion_reference"]


def test_month_import_preview_retry_and_export(client, summary):
    rows = "".join(f"a-{i},2026-02-{i:02},food,100g oats,,\n"
                   f"b-{i},2026-02-{i:02},exercise,,30,6\n" for i in range(1, 29))
    data = {"csv_text": HEADER + rows}
    preview = client.post(BASE + "/preview", json=data).json()
    assert len(preview["rows"]) == 56 and preview["errors"] == []
    assert summary("2026-02-28")["food_logs"] == []
    assert client.post(BASE, json=data).json() == {"imported": 56}
    assert client.post(BASE, json=data).status_code == 409
    assert summary("2026-02-28")["today"]["load"]["chronic"] == 1260
    url = "/api/logs/export.csv?start=2026-02-01&end=2026-02-28"
    imported, = summary("2026-02-28")["exercise_logs"]
    assert (imported["session_type"], imported["source"]) == ("general", "csv")
    report = list(csv.DictReader(io.StringIO(client.get(url).text)))
    assert len(report) == 56
    assert {(r["session_type"], r["source"]) for r in report if r["type"] == "exercise"} == {("general", "csv")}
    with TestClient(app, base_url="https://testserver",
                    headers={"X-Requested-With": "XMLHttpRequest"}) as other:
        assert other.get(url).status_code == 401
        other.post("/api/auth/register", json={"email": "other@example.org",
                   "password": "unrelated fixture only"}).raise_for_status()
        assert len(other.get(url).text.splitlines()) == 1
        assert other.post(BASE, json=data).status_code == 200
    assert len(client.get(url).text.splitlines()) == 57


def test_bad_row_and_repeated_id_leave_no_partial_data(client, summary):
    text = HEADER + "a,2026-12-20,food,100g oats,,\na,2026-12-20,exercise,,50,5\n"
    data = {"csv_text": text + "b,2026-12-20,exercise,,20,12\n"}
    errors = client.post(BASE + "/preview", json=data).json()["errors"]
    assert [r["line"] for r in errors] == [3, 4]
    assert client.post(BASE, json=data).status_code == 409
    assert not summary()["food_logs"]
    assert client.post(BASE, json={"csv_text": HEADER + "a,2026-12-20,food,oats,,\n"}).is_success


def test_non_finite_training_values_are_rejected(client, summary):
    rows = [f"entry{i},2026-12-20,exercise,,{fields}\n"
            for i, fields in enumerate(["NaN,6", "inf,6", "-inf,6", "30,NaN", "30,inf", "30,-inf"])]
    data = {"csv_text": HEADER + "".join(rows)}
    preview = client.post(BASE + "/preview", json=data).json()
    assert [error["line"] for error in preview["errors"]] == [2, 3, 4, 5, 6, 7]
    assert client.post(BASE, json=data).status_code == 409
    assert summary()["exercise_logs"] == []


def test_export_escapes_spreadsheet_formulas(client):
    client.post("/api/food", json={"raw_text": "=1+2", "on_date": "2026-12-20"}).raise_for_status()
    response = client.get("/api/logs/export.csv?start=2026-12-20&end=2026-12-20")
    assert "'=1+2" in response.text
    assert client.post(BASE, json={"csv_text": "wrong,header"}).status_code == 422
