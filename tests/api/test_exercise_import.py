"""Exercise imports use small synthetic rows and never require the network."""
import hashlib
import io
import json
import sys

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

import database
from models import Exercise
from scripts import import_exercises as library
from scripts import run_demo

ROW = {
    "id": "Barbell_Squat", "name": "Barbell Squat", "category": "strength",
    "level": "intermediate", "mechanic": "compound", "force": "push",
    "equipment": "barbell", "primaryMuscles": ["quadriceps"], "secondaryMuscles": ["glutes"],
    "instructions": [" First step. ", "  ", "Next step."],
    "images": ["example/0.jpg"], "image_urls": ["https://example.org/test"], "met": 99,
}


@pytest.fixture
def cache(tmp_path, monkeypatch):
    path = tmp_path / "text.json"
    monkeypatch.setattr(library, "CACHE", path)
    return path


def test_download_keeps_only_text_and_offline_retry_preserves_links(cache, client, summary, monkeypatch):
    raw = json.dumps([ROW]).encode()
    calls = []

    def fetch(url, timeout):
        calls.append(url)
        return io.BytesIO(raw)

    monkeypatch.setattr(library, "urlopen", fetch)
    monkeypatch.setattr(library, "SHA256", hashlib.sha256(raw).hexdigest())
    monkeypatch.setattr(sys, "argv", ["scripts.import_exercises", "--download"])
    session = {"on_date": "2026-12-20", "duration_min": 30, "rpe": 6}
    client.post("/api/exercise", json={**session, "exercise_id": 1}).raise_for_status()
    before = summary()["exercise_logs"]
    library.main()
    assert summary()["exercise_logs"] == before
    text = cache.read_text("utf-8")
    assert "image" not in text and "example" not in text and "met" not in json.loads(text)[0]
    seed, imported = client.get("/api/exercises?q=barbell%20quadriceps").json()
    assert seed["id"] == 1 and seed["met"] == 5
    assert imported["id"] != 1 and imported["name"] == seed["name"]
    assert imported["catalogue"] == "Free Exercise DB" and imported["met"] is None
    with database.SessionLocal() as db:
        item = db.get(Exercise, imported["id"])
        assert item.source_id == "free-exercise-db:Barbell_Squat"
        assert json.loads(item.secondary_muscles) == ["glutes"]
        assert json.loads(item.instructions) == ["First step.", "Next step."]
        assert item.image_urls is None and item.force == "push" and item.mechanic == "compound"
    client.post("/api/exercise", json={**session, "exercise_id": imported["id"]}).raise_for_status()
    saved = summary()
    assert saved["today"]["load"]["acute"] == 360
    assert imported in [log["exercise"] for log in saved["exercise_logs"]]
    monkeypatch.setattr(sys, "argv", ["scripts.import_exercises"])
    library.main()
    assert calls == [library.URL]
    assert client.get("/api/exercises?q=squat").json() == [seed, imported]
    assert summary() == saved


def test_bad_download_preserves_previous_snapshot(cache, monkeypatch):
    cache.write_bytes(b"previous")
    monkeypatch.setattr(library, "urlopen", lambda *a, **kw: io.BytesIO(b"unverified"))
    with pytest.raises(ValueError, match="pinned revision"):
        library.download()
    assert cache.read_bytes() == b"previous"


@pytest.mark.parametrize("rows", [
    [], [ROW, ROW], [ROW, {**ROW, "id": "B", "primaryMuscles": [" "]}],
    [{**ROW, "instructions": "bad"}], [{**ROW, "id": "../wrong"}],
])
def test_invalid_snapshot_is_rejected_before_insertion(cache, seeded_db, monkeypatch, rows):
    cache.write_text(json.dumps(rows))
    monkeypatch.setattr(sys, "argv", ["scripts.import_exercises"])
    with pytest.raises(ValueError):
        library.main()
    with database.SessionLocal() as db:
        assert db.scalars(select(Exercise.id)).all() == [1]


def test_insert_failure_rolls_back_whole_batch(cache, seeded_db, monkeypatch):
    cache.write_text(json.dumps([ROW, {**ROW, "id": "Fail"}]))
    monkeypatch.setattr(sys, "argv", ["scripts.import_exercises"])
    with database.current_engine().begin() as conn:
        conn.exec_driver_sql("""
            CREATE TRIGGER reject_second BEFORE INSERT ON exercises
            WHEN NEW.source_id = 'free-exercise-db:Fail'
            BEGIN SELECT RAISE(ABORT, 'second row'); END
        """)
    with pytest.raises(IntegrityError, match="second row"):
        library.main()
    with database.SessionLocal() as db:
        assert db.scalars(select(Exercise.id)).all() == [1]


def test_disposable_demo_uses_local_text_with_missing_steps(cache, monkeypatch, db_paths):
    cache.write_text(json.dumps([{**ROW, "instructions": [], "secondaryMuscles": []}]))
    monkeypatch.setattr(sys, "argv", ["scripts.run_demo"])

    def serve(*args, **kwargs):
        with database.SessionLocal() as db:
            rows = db.scalars(select(Exercise).order_by(Exercise.id)).all()
            assert len(rows) == 11
            assert rows[-1].instructions is None and rows[-1].secondary_muscles == "[]"

    monkeypatch.setattr(run_demo.uvicorn, "run", serve)
    run_demo.main()
    assert not any(path.exists() for path in db_paths.values())
