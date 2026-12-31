"""Replay the pinned Stage 1 extracts in a disposable SQLite database."""
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sqlalchemy import select

import database
from domain.resolver import preview, select_entry
from models import FoodLog, FoodPortion
from scripts.evaluate_resolver import add_fixtures
from scripts.import_catalogue import load
from scripts.import_portions import import_portions
from scripts.init_db import main as init_db


def check(directory, *, legacy):
    init_db(catalogue=not legacy)
    sr, foundation = directory / "sr.zip", directory / "foundation.zip"
    with database.SessionLocal.begin() as db:
        add_fixtures(db)
        db.flush()
        logs = select(FoodLog.__table__).order_by(FoodLog.id)
        history = db.execute(logs).all()
        report = load(db, sr, foundation, directory / "off-short.csv", 10000, directory / "branded.csv")
        assert report["total"] == (44096 if legacy else 44098)
        report["imports"] = []
        original = None
        for attempt in range(2):
            counts = {source: import_portions(db, source, path)
                      for source, path in [("usda_sr", sr), ("usda_foundation", foundation)]}
            report["imports"].append(counts)
            current = db.execute(select(FoodPortion.__table__).order_by(FoodPortion.id)).all()
            if attempt:
                assert current == original and all(r["inserted"] == 0 for r in counts.values())
            original = current
            assert db.execute(logs).all() == history

        report["choices"] = {}
        for text in ("banana", "120g banana", "1 medium banana", "tuna", "120g tuna", "1 can of tuna"):
            result = preview(db, text)
            assert result["needs_confirmation"] and result["entry"]["quantity_g"] is None
            report["choices"][text] = [c["quantity_g"] for c in result["candidates"]]
        if legacy:
            assert all(g is None for g in report["choices"]["1 medium banana"])

        cases = [("1 can of tuna", 173709, 93158, 315), ("1 can of tuna", 334194, 121697, 107),
                 ("2 slices of bread whole wheat commercially prepared", 172688, 91108, 64)]
        if not legacy:
            cases += [("1 medium banana", 173944, 93515, 118), ("half a cup of banana", 173944, 93511, 112.5),
                      ("1 cup of banana", 173944, 93512, 150)]
        report["simulated_confirmations"] = []
        for text, fdc, code, expected in cases:
            item, = [c for c in preview(db, text)["candidates"]
                     if f"FDC {fdc} · portion {code}" in (c.get("portion_reference") or "")]
            assert item["quantity_g"] == expected
            entry = select_entry(db, text, item["food_id"], expected, portion_id=item["portion_id"])
            assert entry["quantity_g"] == expected and entry["portion_source"] == "usda_portion"
            report["simulated_confirmations"].append([text, entry["portion_reference"], expected])
        assert db.execute(logs).all() == history
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--legacy", action="store_true", help="Reproduce the two original SR ID collisions")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp, patch.dict(database.DATABASES, {"development": Path(tmp) / "check.db"}), \
            patch.dict(os.environ, {"FYP_DB_ENV": "development"}):
        print(json.dumps(check(args.directory, legacy=args.legacy), indent=2))
