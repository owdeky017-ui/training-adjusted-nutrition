"""Rehearse a cutover and recovery using synthetic rows and a private local schema."""
import argparse
import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateSchema, DropSchema

import database
from main import app
from models import Base, FoodLog, User
from scripts.benchmark_summary import benchmark, populate
from scripts.import_catalogue import load
from domain.resolver import preview


@contextmanager
def local_schema():
    url = os.environ["FYP_REHEARSAL_URL"]
    schema = "fyp_" + uuid4().hex
    admin = database.postgres_engine(url)
    pg = database.postgres_engine(url, schema=schema)
    with admin.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        yield pg
    finally:
        pg.dispose()
        with admin.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        admin.dispose()


def transfer(source, target):
    meta = Base.metadata
    counts = {}
    with source.connect() as old, target.begin() as new:
        meta.create_all(new)
        for table in meta.sorted_tables:
            rows = old.execute(sa.select(table)).mappings()
            total = 0
            for batch in rows.partitions(500):
                new.execute(table.insert(), [dict(r) for r in batch])
                total += len(batch)
            if table.autoincrement_column is not None:
                col = table.autoincrement_column
                maximum = new.scalar(sa.select(sa.func.max(col)))
                if maximum:
                    new.execute(sa.text("SELECT setval(pg_get_serial_sequence(:name, :col), :n)"),
                                {"name": table.name, "col": col.name, "n": maximum})
            assert new.scalar(sa.select(sa.func.count()).select_from(table)) == total
            counts[table.name] = total
    return counts


def exercise_backend(engine):
    database.SessionLocal.configure(bind=engine)
    with database.SessionLocal() as db:
        initial = db.scalar(sa.select(sa.func.count()).select_from(FoodLog))
        maximum = db.scalar(sa.select(sa.func.max(User.id)))
        user = User(email="rollback@example.org", password_hash="fixture")
        db.add(user)
        db.flush()
        assert user.id > maximum
        db.rollback()
        assert db.get(User, user.id) is None
        db.add(FoodLog(user_id=99999, logged_at="2026-11-28T00:00:00", raw_text="bad owner"))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        else:
            raise AssertionError("An invalid owner was accepted")
        assert db.scalar(sa.select(sa.func.count()).select_from(FoodLog)) == initial
        lookups = {}
        for label in ["100g oats", "100g chiken breast", "unknownxyz"]:
            start = time.perf_counter()
            result = preview(db, label)
            lookups[label] = {"ms": round(1000 * (time.perf_counter() - start), 3),
                              "candidates": [c["food_id"] for c in result["candidates"]]}
    results = benchmark(10)
    with TestClient(app, base_url="https://testserver",
                    headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        client.post("/api/auth/login", json={"email": "bench@example.org",
                                             "password": "only a synthetic test"}).raise_for_status()
        history = client.get("/api/profile").json()["history"]
        assert len(history) == 2
        data = {"raw_text": "100g porridge oats", "unresolved": True, "on_date": "2026-11-28"}
        client.post("/api/food", json=data).raise_for_status()
        log = client.get("/api/summary?on_date=2026-11-28").json()["food_logs"]
        added = max(log, key=lambda x: x["id"])
        client.delete(f"/api/food/{added['id']}").raise_for_status()
        for text, grams in [("1 bowl of white rice cooked", 180), ("1 cup of broccoli steamed", 100)]:
            response = client.post("/api/food/preview", json={"raw_text": text})
            response.raise_for_status()
            candidates = response.json()["candidates"]
            # A larger catalogue can introduce more candidates for the same name.
            assert any(item["quantity_g"] == grams and item["portion_source"] == "food_portion"
                       for item in candidates)
        invalid = {"raw_text": "100g porridge oats", "food_id": 2_147_483_648, "quantity_g": 100}
        assert client.post("/api/food", json=invalid).status_code == 422
        for raw in ("0g oats", "100.0001 kg oats", "2 cans of oats"):
            result = client.post("/api/food/preview", json={"raw_text": raw}).json()
            assert result["entry"]["method"] == "unresolved" and result["entry"]["quantity_g"] is None
            assert result["candidates"] == []
        exercise, = client.get("/api/exercises", params={"q": "barbell glutes"}).json()
        assert exercise["name"] == "Barbell Squat"
        filters = client.get("/api/exercises/filters").json()
        assert "glutes" in filters["muscles"]
        library = client.get("/api/exercises/library", params={
            "muscle": "glutes", "equipment": "barbell", "level": "intermediate", "q": "squat",
        }).json()
        assert library["total"] == 1 and library["items"][0]["id"] == exercise["id"]
        detail = client.get(f"/api/exercises/{exercise['id']}").json()
        assert detail["instructions"] is None and "image_urls" not in detail
        workout = client.post("/api/exercise", json={
            "on_date": "2026-11-28", "exercise_id": exercise["id"], "session_type": "strength",
            "heart_rate": {"average": {"bpm": 145, "source": "device_reading"},
                           "resting": {"bpm": 58}, "estimate_for_age": 22},
            "duration_min": 30, "rpe": 6, "sets": 4, "reps": 8, "weight_kg": 80, "workout_kcal": 225,
        })
        workout.raise_for_status()
        log_id = workout.json()["id"]
        records = client.get("/api/summary?on_date=2026-11-28").json()["exercise_logs"]
        added = next(row for row in records if row["id"] == log_id)
        assert added["session_type"] == "strength" and added["source"] == "manual"
        assert added["exercise"] == exercise and added["session_rpe"] == 180
        assert added["trimp"] == workout.json()["trimp"] == 42.9
        assert added["trimp_reason"] is None
        assert added["heart_rate"] == workout.json()["heart_rate"] == {
            "average": {"bpm": 145, "source": "device_reading"},
            "resting": {"bpm": 58, "source": "manual"},
            "maximum": {"bpm": 192.6, "source": "tanaka_2001", "age": 22},
            "profile_sex": "male",
        }
        assert added["volume_load"] == 2560 and added["workout_kcal"] == 225
        client.delete(f"/api/exercise/{log_id}").raise_for_status()
        run = client.post("/api/exercise", json={
            "on_date": "2026-11-28", "session_type": "running",
            "duration_min": 25, "rpe": 5, "distance_km": 5.125,
        })
        run.raise_for_status()
        records = client.get("/api/summary?on_date=2026-11-28").json()["exercise_logs"]
        saved = next(row for row in records if row["id"] == run.json()["id"])
        assert saved["distance_km"] == 5.125 and saved["session_rpe"] == 125
        client.delete(f"/api/exercise/{saved['id']}").raise_for_status()
        assert client.get("/api/exercises?q=squat").json() == [exercise]
        assert client.get("/api/summary?on_date=2026-11-28").json() == results[1]["response"]
    return {"lookups": lookups, "summary": results, "history": history}


def snapshot(source, target):
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
        assert not dst.execute("PRAGMA foreign_key_check").fetchall()


def rehearse(tmp, directory, off):
    source = database.current_engine()
    report = {}
    populate()
    if directory:
        with database.SessionLocal.begin() as db:
            report["catalogue"] = load(db, directory / "sr.zip", directory / "foundation.zip",
                                       directory / off, 10000, directory / "branded.csv")
    original = database.database_path()
    snapshot(original, tmp / "backup.db")
    try:
        with local_schema() as target:
            start = time.perf_counter()
            report["rows"] = transfer(source, target)
            report["transfer_seconds"] = time.perf_counter() - start
            with target.connect() as conn:
                report["postgres_version"] = conn.exec_driver_sql("SHOW server_version").scalar()
                report["pg_bytes"] = conn.exec_driver_sql(
                    "SELECT sum(pg_total_relation_size(oid)) FROM pg_class "
                    "WHERE relnamespace=current_schema()::regnamespace AND relkind='r'").scalar()
                report["pg_bytes"] = int(report["pg_bytes"])
            report["sqlite_bytes"] = original.stat().st_size
            report["sqlite"] = exercise_backend(source)
            report["postgres"] = exercise_backend(target)
            restored_path = tmp / "restored.db"
            snapshot(tmp / "backup.db", restored_path)
            restored = database.sqlite_engine(lambda: database._open(restored_path))
            try:
                report["restored"] = exercise_backend(restored)
            finally:
                restored.dispose()
            reference = report["sqlite"]
            for key in ["postgres", "restored"]:
                assert report[key]["history"] == reference["history"]
                for label, item in reference["lookups"].items():
                    assert report[key]["lookups"][label]["candidates"] == item["candidates"]
                for x, y in zip(reference["summary"], report[key]["summary"], strict=True):
                    assert x["response"] == y["response"], (key, x["days"])
            report["checks"] = "Full summaries, histories, food and exercise lookups, strength volume, distance, workout energy, heart rate snapshots, TRIMP, IDs, rollback, FK and write/delete passed."
    finally:
        database.SessionLocal.configure(bind=source)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--off", default="off.csv")
    args = parser.parse_args()
    with TemporaryDirectory() as root, patch.dict(database.DATABASES,
            {"demo": Path(root) / "demo.db"}), patch.dict(os.environ, {"FYP_DB_ENV": "demo"}):
        result = rehearse(Path(root), args.directory, args.off)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(result["checks"])
