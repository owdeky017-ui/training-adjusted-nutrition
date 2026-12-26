"""Small labelled regression set for selection, units and missing values."""
import json
import statistics
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import database
from domain import resolver
from models import Food
from scripts.init_db import main as init_db

# Independent fixture expectations, including a deliberate brand collision.
# Text, expected ID, grams, ask before choosing, kcal, protein, carb, fat.
DEVELOPMENT = [
    ("100g oats", 3, 100, False, 375, 11, 60, 7),
    ("200g chicken breast", 1, 200, False, 330, 62, 0, 7.2),
    ("100g porridge oatz", 3, 100, True, 375, 11, 60, 7),
]
EVALUATION = [
    ("0.2 kg chicken breast", 1, 200, False, 330, 62, 0, 7.2),
    ("two slices wholemeal bread", 2, 76, False, 187.7, 9.9, 31.2, 2.6),
    ("bread whole wheat", 2, 38, False, 93.9, 4.9, 15.6, 1.3),
    ("100g porridge oats", 3, 100, False, 375, 11, 60, 7),
    ("100g chiken breast", 1, 100, True, 165, 31, 0, 3.6),
    ("100g rolled grain sample", 5, 100, True, 340, 9, 60, 6),
    ("100g sample incomplete", 6, 100, False, 200, None, 25, 4),
    ("unlisted zzzxyz", None, None, False, None, None, None, None),
]


def add_fixtures(db):
    for i, name, kcal, protein, carb, fat in [
        (4, "rolled grain sample", 420, 16, 62, 12),
        (5, "rolled grain sample", 340, 9, 60, 6),
        (6, "sample incomplete", 200, None, 25, 4),
    ]:
        db.add(Food(id=i, source="fixture", source_id=str(i), name=name, name_norm=name,
                    brand=f"Sample {i}", kcal_100g=kcal, protein_100g=protein,
                    carb_100g=carb, fat_100g=fat))


def evaluate(db, cases):
    errors = {key: [] for key in ("kcal", "protein_g", "carb_g", "fat_g")}
    rows = []
    for text, expected, grams, ask, *values in cases:
        start = time.perf_counter()
        if hasattr(resolver, "preview"):
            result = resolver.preview(db, text)
            choices = result["candidates"]
            prompted = result["needs_confirmation"]
            automatic = None if prompted else result["entry"]["food_id"]
            chosen = next((c for c in choices if c["food_id"] == expected), result["entry"])
        else:
            chosen = resolver.resolve(db, text)
            automatic = chosen["food_id"]
            prompted = False
        elapsed = (time.perf_counter() - start) * 1000
        correct = chosen["food_id"] == expected and chosen["quantity_g"] == grams
        for key, value in zip(errors, values, strict=True):
            actual = chosen[key]
            if actual is not None and value is not None:
                errors[key].append(abs(value - actual))
            if actual != value:
                correct = False
        rows.append(dict(text=text, expected=expected, automatic=automatic, prompted=prompted,
                         expected_prompt=ask, correct_after_selection=correct,
                         latency_ms=round(elapsed, 3)))
    return dict(cases=rows, prompts=sum(r["prompted"] for r in rows),
                wrong_auto=sum(r["automatic"] is not None and r["automatic"] != r["expected"]
                               for r in rows),
                correct=sum(r["correct_after_selection"] for r in rows),
                mae={k: dict(n=len(v), value=statistics.mean(v) if v else None)
                     for k, v in errors.items()})


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp, patch.dict(database.DATABASES,
            {"development": Path(tmp) / "fyp.db"}), patch.dict("os.environ", {"FYP_DB_ENV": "development"}):
        init_db()
        with database.SessionLocal.begin() as db:
            add_fixtures(db)
            result = {"development": evaluate(db, DEVELOPMENT),
                      "evaluation": evaluate(db, EVALUATION)}
            args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
