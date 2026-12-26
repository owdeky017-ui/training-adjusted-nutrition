"""Compare repeat imports and labelled lookups without touching an application file."""
import argparse
import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sqlalchemy import select

import database
from domain import resolver
from log_csv import inspect_upload
from models import FoodLog
from scripts.evaluate_resolver import EVALUATION, add_fixtures, evaluate
from scripts.import_catalogue import load
from scripts.init_db import main as init_db


def measure_csv():
    """Preview and revalidate 500 rows. Roll back the isolated test insert."""
    text = "import_id,date,type,food,duration_min,rpe\n" + "".join(
        f"item-{i},2026-11-21,food,100g {label},,\n"
        for i in range(500)
        for label in ["chiken breast" if i % 5 == 0 else "chicken breast"]
    )
    timings = {}
    with patch.object(resolver.process, "extract", wraps=resolver.process.extract) as ranking:
        with database.SessionLocal() as db:
            for stage in ("preview", "revalidate_and_flush"):
                start = time.perf_counter()
                report, records = inspect_upload(db, 1, text)
                assert not report["errors"] and len(report["rows"]) == 500
                if stage == "revalidate_and_flush":
                    db.add_all(records)
                    db.flush()
                timings[stage] = round(1000 * (time.perf_counter() - start), 2)
            db.rollback()
        assert ranking.call_count == 0
    return dict(rows=500, unresolved=sum(row["unresolved"] for row in report["rows"]),
                ranking_calls=ranking.call_count, elapsed_ms=timings)


def measure(directory, off_file):
    init_db()
    with database.SessionLocal.begin() as db:
        add_fixtures(db)
        db.flush()
        before = evaluate(db, EVALUATION)
        logs = db.execute(select(FoodLog.__table__).order_by(FoodLog.id)).all()
    imports = []
    for _ in range(2):
        start = time.perf_counter()
        with database.SessionLocal.begin() as db:
            report = load(db, directory / "sr.zip", directory / "foundation.zip",
                          directory / off_file, 10000, directory / "branded.csv")
            assert db.execute(select(FoodLog.__table__).order_by(FoodLog.id)).all() == logs
        imports.append(dict(report=report, seconds=time.perf_counter() - start))
    assert imports[0]["report"]["total"] == imports[1]["report"]["total"]
    with database.SessionLocal() as db:
        return dict(before=before, expanded=evaluate(db, EVALUATION), imports=imports,
                    bytes_with_indexes=database.database_path().stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--off", default="off.csv")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp, patch.dict(database.DATABASES,
            {"development": Path(tmp) / "fyp.db"}), patch.dict(os.environ, {"FYP_DB_ENV": "development"}):
        result = measure(args.directory, args.off)
        result["csv"] = measure_csv()
    args.report.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(result["imports"], result["bytes_with_indexes"], result["expanded"]["correct"])
