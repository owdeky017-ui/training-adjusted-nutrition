"""Shared exercise metadata and private session records."""
import pytest
from sqlalchemy import select

from models import Exercise, ExerciseLog

DAY = "2026-12-20"
SESSION = {"on_date": DAY, "duration_min": 30, "rpe": 6}


def test_library_is_private_to_signed_in_visitors(browser):
    assert browser.get("/api/exercises").status_code == 401


@pytest.mark.parametrize("query", ["", "  sQuaT  ", "barbell", "GLUTES"])
def test_name_equipment_or_muscle_search(client, query):
    data = client.get("/api/exercises", params={"q": query}).json()
    assert data == [{"id": 1, "name": "Barbell Squat", "equipment": "barbell",
                     "primary_muscles": ["quadriceps", "glutes"], "met": 5.0}]


def test_search_combines_words_across_fields_in_any_order(client, session):
    session.add(Exercise(source_id="incline", name="Incline Dumbbell Bench Press",
                         equipment="dumbbell", primary_muscles='["chest","triceps"]'))
    session.commit()

    def names(query):
        hits = client.get("/api/exercises", params={"q": query}).json()
        return [item["name"] for item in hits]

    assert names("  GLUTES   barbell ") == ["Barbell Squat"]
    assert names("press dumbbell") == ["Incline Dumbbell Bench Press"]
    assert names("dumbbell press") == ["Incline Dumbbell Bench Press"]
    assert names("press glutes") == []
    assert names("dumbbell bench press chest missing") == []
    assert names("dumbbell bench press chest incline missing") == ["Incline Dumbbell Bench Press"]


def test_catalogue_search_is_literal_and_bounded(client, session):
    session.add_all(Exercise(source_id=f"demo-{i}", name=f"Press {i:02d}") for i in range(25))
    session.commit()
    assert client.get("/api/exercises?q=%25").json() == []
    assert client.get("/api/exercises?q=_").json() == []
    assert client.get("/api/exercises", params={"q": "x"*101}).status_code == 422
    items = client.get("/api/exercises?q=press").json()
    assert len(items) == 20
    assert items[0]["name"] == "Press 00" and items[-1]["name"] == "Press 19"
    assert items[0]["met"] is None
    assert items[0]["equipment"] is None and items[0]["primary_muscles"] == []


@pytest.mark.parametrize("invalid", [0, -1, True, 1.5, "1", 999, 2**64])
def test_bad_exercise_id_is_rejected_without_writing(client, summary, invalid):
    before = summary(DAY)
    response = client.post("/api/exercise", json={**SESSION, "exercise_id": invalid})
    assert response.status_code == 422
    assert summary(DAY) == before


def test_free_and_linked_session_load_and_deletion(client, summary, session):
    exercise, = client.get("/api/exercises?q=squat").json()
    free = {**SESSION, "duration_min": 60, "rpe": 7, "session_type": "basketball"}
    client.post("/api/exercise", json=free).raise_for_status()
    before = summary(DAY)
    assert before["today"]["load"]["acute"] == 420
    result = client.post("/api/exercise", json={**SESSION, "exercise_id": exercise["id"], "session_type": "strength"})
    result.raise_for_status()
    saved = result.json()
    assert saved["session_rpe"] == 180
    assert saved["exercise"] == exercise
    assert session.scalar(select(ExerciseLog.exercise_id).where(ExerciseLog.id == saved["id"])) == 1
    current = summary(DAY)
    assert current["today"]["load"]["acute"] == 600
    linked, unlinked = current["exercise_logs"]
    assert linked["exercise"] == exercise and linked["id"] == saved["id"]
    assert (linked["session_type"], linked["source"]) == ("strength", "manual")
    assert (unlinked["session_type"], unlinked["source"]) == ("basketball", "manual")
    assert linked["exercise_id"] == 1 and unlinked.get("exercise") is None
    assert summary("2026-12-21")["exercise_logs"] == []
    client.delete(f"/api/exercise/{saved['id']}").raise_for_status()
    assert summary(DAY) == before
    assert client.get("/api/exercises").json() == [exercise]


def test_historical_metadata_is_unknown_and_load_is_preserved(session, summary):
    session.add(ExerciseLog(user_id=1, performed_at=f"{DAY}T09:00:00", duration_min=20, rpe=5))
    session.commit()
    data = summary(DAY)
    old, = data["exercise_logs"]
    assert old["session_type"] is None and old["source"] is None
    assert old["session_rpe"] == data["today"]["load"]["acute"] == 100


def test_cannot_inject_another_owner_or_forge_catalogue_details(client, summary):
    for extra in [{"user_id": 2}, {"exercise": {"name": "Fake"}}, {"met": 42},
                  {"source": "csv"}, {"session_type": "unknown"}, {"exercise_ids": [1, 2]}]:
        assert client.post("/api/exercise", json={**SESSION, "exercise_id": 1, **extra}).status_code == 422
    assert summary(DAY)["exercise_logs"] == []
