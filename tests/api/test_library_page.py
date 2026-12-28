"""The full library is an authenticated, read-only view over the same exercise IDs."""
import json

import pytest
from sqlalchemy import event

import database
from models import Exercise

BASE = "/api/exercises"


@pytest.mark.parametrize("suffix", ["/filters", "/library", "/1"])
def test_library_requires_login(browser, suffix):
    assert browser.get(BASE + suffix).status_code == 401


def test_filters_require_whole_muscle_names_and_intersect(client, session):
    session.add_all([
        Exercise(source_id="free-exercise-db:One", name="One-arm Row", equipment="dumbbell",
                 primary_muscles='["middle back", "lats"]', secondary_muscles='["biceps"]', level="expert"),
        Exercise(source_id="Two", name="One-arm Row", equipment="dumbbell", primary_muscles='["lats"]',
                 level="beginner"),
        Exercise(source_id="Three", name="Other", primary_muscles=None),
    ])
    session.commit()
    filters = client.get(BASE + "/filters").json()
    assert {"glutes", "middle back", "lats"} <= set(filters["muscles"])
    assert "biceps" not in filters["muscles"]
    assert filters["equipment"] == ["barbell", "dumbbell"]
    assert {"beginner", "expert"} <= set(filters["levels"])

    def find(**params):
        return client.get(BASE + "/library", params=params).json()

    result = find(q="row dumbbell", muscle=" LATS ", equipment="Dumbbell", level="Expert")
    assert result["total"] == 1
    assert result["items"][0]["catalogue"] == "Free Exercise DB"
    assert result["items"][0]["level"] == "expert"
    assert find(muscle="lats")["total"] == 2
    assert find(muscle="back")["total"] == find(muscle="biceps")["total"] == 0
    assert find(muscle="middle back", level="beginner")["total"] == 0
    assert find(muscle="%", q="_")["items"] == []
    assert find(muscle="glutes", equipment="barbell")["items"][0]["id"] == 1


def test_paging_neither_skips_nor_repeats_names_and_limits_sql(client, session):
    session.add_all(Exercise(source_id=f"local-{i}", name="Duplicate") for i in range(25))
    session.commit()
    statements = []

    def track(conn, cursor, statement, params, context, many):
        if "from exercises" in statement.lower():
            statements.append(statement.lower())

    engine = database.current_engine()
    event.listen(engine, "before_cursor_execute", track)
    try:
        pages = [client.get(BASE + "/library", params={"q":"duplicate", "page":p}).json()
                 for p in (1, 2, 3, 4)]
    finally:
        event.remove(engine, "before_cursor_execute", track)
    assert len(statements) == 8
    assert all("instructions" not in q and "image_urls" not in q for q in statements)
    assert [len(page["items"]) for page in pages] == [12, 12, 1, 0]
    assert all(page["total"] == 25 and page["page_size"] == 12 for page in pages)
    ids = [row["id"] for page in pages for row in page["items"]]
    assert ids == sorted(set(ids)) and len(ids) == 25
    assert len(client.get(BASE + "?q=duplicate").json()) == 20


def test_detail_preserves_unknowns_and_adds_no_load_until_saved(client, session, summary):
    first = Exercise(source_id="free-exercise-db:Row", name="Row", primary_muscles='["lats"]',
                     secondary_muscles='[]', equipment="cable", category="strength", level="beginner",
                     mechanic="compound", force="pull", instructions=json.dumps(["First.", "Second."]),
                     image_urls="should never be included")
    second = Exercise(source_id="local", name="Row")
    session.add_all([first, second])
    session.commit()
    baseline = summary()
    assert client.get(BASE + "/library?q=Row").json()["total"] == 2
    a = client.get(f"{BASE}/{first.id}").json()
    b = client.get(f"{BASE}/{second.id}").json()
    assert a["name"] == b["name"] == "Row" and a["id"] != b["id"]
    assert a["instructions"] == ["First.", "Second."] and a["secondary_muscles"] == []
    assert a["catalogue"] == "Free Exercise DB" and a["equipment"] == "cable"
    assert (a["force"], a["mechanic"], a["category"]) == ("pull", "compound", "strength")
    assert "image_urls" not in a and "source_id" not in a
    assert b["primary_muscles"] == [] and b["secondary_muscles"] is None
    assert b["instructions"] is b["level"] is b["equipment"] is None
    assert summary() == baseline
    saved = client.post("/api/exercise", json={"on_date":"2026-12-20", "duration_min":24,
                        "rpe":6, "exercise_id":a["id"]})
    saved.raise_for_status()
    log, = summary()["exercise_logs"]
    assert log["exercise_id"] == a["id"] and log["session_rpe"] == 144


@pytest.mark.parametrize("suffix,code", [
    ("/0", 422), ("/99999999999999999999", 422), ("/999", 404),
    ("/library?page=0", 422), ("/library?q=" + "a"*101, 422), ("/library?level=" + "x"*81, 422),
])
def test_bad_library_requests(client, suffix, code):
    assert client.get(BASE + suffix).status_code == code
