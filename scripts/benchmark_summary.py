"""Time complete, authenticated requests against disposable data only."""
import argparse
import json
import math
import statistics
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import event

import auth
import database
from main import app
from models import ExerciseLog, FoodLog, ProfileHistory, User
from scripts import seed_demo
from scripts.activate_owner import activate


def populate():
    seed_demo.main()
    with database.SessionLocal.begin() as db:
        other = User(email="other@example.org", password_hash="fixture")
        db.add(other)
        db.flush()
        db.add(ProfileHistory(user_id=1, valid_until="2026-11-18", weight_kg=72,
                              height_cm=178, age=22, sex="male", activity_factor=1.55))
        for owner in (1, other.id):
            db.add(ExerciseLog(user_id=owner, performed_at="2026-11-20T09:00:00",
                               duration_min=25, rpe=6))
            db.add(FoodLog(user_id=owner, logged_at="2026-11-19T13:00:00", raw_text="unknown"))


def measure(client, span, runs):
    statements = []
    timings = []

    def count(conn, cursor, statement, params, context, many):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    engine = database.SessionLocal.kw["bind"]
    event.listen(engine, "before_cursor_execute", count)
    try:
        for i in range(runs + 1):
            statements.clear()
            start = time.perf_counter()
            response = client.get("/api/summary", params={"on_date": "2026-11-28", "days": span})
            timings.append(round((time.perf_counter() - start) * 1000, 3))
            response.raise_for_status()
            if i == 0:
                reference = response.json()
                queries = len(statements)
            assert response.json() == reference and len(statements) == queries
    finally:
        event.remove(engine, "before_cursor_execute", count)
    warm = timings[1:]
    return {"days": span, "selects": queries, "first_ms": timings[0],
            "median_ms": statistics.median(warm),
            "p95_ms": sorted(warm)[math.ceil(.95 * runs) - 1], "warm_ms": warm,
            "response": reference}


def benchmark(runs):
    with TestClient(app, base_url="https://testserver",
                    headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        credentials = {"email": "bench@example.org", "password": "only a synthetic test"}
        activate(auth.Registration(**credentials))
        client.post("/api/auth/login", json=credentials).raise_for_status()
        return [measure(client, span, runs) for span in (7, 28, 60)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp, patch.dict(database.DATABASES,
            {"demo": Path(tmp) / "demo.db"}), patch.dict("os.environ", {"FYP_DB_ENV": "demo"}):
        populate()
        results = benchmark(30)
    if args.compare:
        baseline = json.loads(args.compare.read_text(encoding="utf-8"))
        assert [x["response"] for x in results] == [x["response"] for x in baseline]
        print("All three full JSON payloads match.")
    args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    for row in results:
        print({k: v for k, v in row.items() if k not in ("response", "warm_ms")})
