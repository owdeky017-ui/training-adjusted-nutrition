"""Stream selected FoodData Central CSV archives and per-100 g Open Food Facts extracts."""
import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from io import TextIOWrapper
from itertools import batched
from pathlib import Path
from zipfile import ZipFile

from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql, sqlite

from database import SessionLocal
from domain.resolver import norm
from models import Food


def archive_rows(archive, table):
    name, = [name for name in archive.namelist() if Path(name).name == table + ".csv"]
    with archive.open(name) as stream:
        yield from csv.DictReader(TextIOWrapper(stream, encoding="utf-8-sig", newline=""))


def usda_rows(path):
    with ZipFile(path) as archive:

        # Choose by nutrient number AND unit. Ignore kJ and non-gram macro fields.
        nutrients = {r["id"]: r["nutrient_nbr"] for r in archive_rows(archive, "nutrient")
                     if (r["nutrient_nbr"], r["unit_name"].upper()) in
                     {("208", "KCAL"), ("957", "KCAL"), ("958", "KCAL"),
                      ("203", "G"), ("204", "G"), ("205", "G")}}
        values = defaultdict(dict)
        for r in archive_rows(archive, "food_nutrient"):
            number = nutrients.get(r["nutrient_id"])
            if number and r["amount"]:
                values[r["fdc_id"]][number] = r["amount"]
        for food in archive_rows(archive, "food"):
            v = values.get(food["fdc_id"], {})
            yield dict(code=food["fdc_id"], name=food["description"],
                       kcal=v.get("208") or v.get("957") or v.get("958"),
                       protein=v.get("203"), carb=v.get("205"), fat=v.get("204"))


def off_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def validated(rows, source, counts):
    for row in rows:
        counts["read"] += 1
        name = (row.get("name") or "").strip()
        code = (row.get("code") or "").strip()
        key = norm(name)
        if not code or not key:
            counts["missing_identity"] += 1
            continue
        try:
            values = [float(row[k]) for k in ("kcal", "protein", "carb", "fat")]
        except (TypeError, KeyError, ValueError):
            counts["missing_or_invalid"] += 1
            continue
        if not all(math.isfinite(x) and 0 <= x <= limit
                   for x, limit in zip(values, [1000, 100, 100, 100], strict=True)):
            counts["out_of_range"] += 1
            continue
        kcal, protein, carb, fat = values
        yield dict(source=source, source_id=code, name=name, name_norm=key,
                   brand=row.get("brand") or None, kcal_100g=kcal, protein_100g=protein,
                   carb_100g=carb, fat_100g=fat)


def insert_foods(db, records):
    insert = postgresql.insert if db.get_bind().dialect.name == "postgresql" else sqlite.insert
    stmt = insert(Food).values(records).on_conflict_do_nothing(
        index_elements=[Food.source, Food.source_id]).returning(Food.id)
    return len(db.scalars(stmt).all())


def import_rows(db, source, rows, limit=None):
    counts = Counter()
    for batch in batched(validated(rows, source, counts), 200):
        if limit is not None:
            batch = batch[:limit - counts["accepted"]]
        counts["accepted"] += len(batch)
        counts["inserted"] += insert_foods(db, list(batch))
        if limit is not None and counts["accepted"] >= limit:
            break
    counts["duplicates"] = counts["accepted"] - counts["inserted"]
    return dict(counts)


def load(db, sr, foundation, off, limit, branded=None):
    report = {}
    for source, path in [("usda_sr", sr), ("usda_foundation", foundation),
                         ("usda_branded", branded), ("off", off)]:
        if path:
            rows = off_rows(path) if source in {"off", "usda_branded"} else usda_rows(path)
            report[source] = import_rows(db, source, rows, limit if source == "off" else None)
    report["total"] = db.scalar(select(func.count()).select_from(Food))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sr", type=Path)
    parser.add_argument("--foundation", type=Path)
    parser.add_argument("--off", type=Path)
    parser.add_argument("--branded", type=Path)
    parser.add_argument("--off-limit", type=int, default=40000)
    args = parser.parse_args()
    if args.off_limit <= 0 or not any((args.sr, args.foundation, args.off, args.branded)):
        parser.error("Choose at least one source and a positive limit.")
    with SessionLocal.begin() as db:
        report = load(db, args.sr, args.foundation, args.off, args.off_limit, args.branded)
    print(json.dumps(report, indent=2))
