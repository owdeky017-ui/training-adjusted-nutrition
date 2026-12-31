"""Attach USDA portion references to an already imported catalogue, without changing meals."""
import argparse
from collections import Counter
import json
from itertools import batched
from pathlib import Path
import re
from zipfile import ZipFile

from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite

from database import SessionLocal
from domain.portions import SOURCES, classify, positive
from models import Food, FoodPortion
from scripts.import_catalogue import archive_rows


def release(archive, data_type):
    folders = {Path(n).parent for n in archive.namelist()
               if Path(n).name in {"food.csv", "food_portion.csv", "measure_unit.csv"}}
    folder, = folders
    match = re.fullmatch(rf"FoodData_Central_{data_type}_csv_(\d{{4}}-\d{{2}}(?:-\d{{2}})?)", folder.name)
    if not match:
        raise ValueError(f"Expected a dated USDA {data_type} archive")
    return match[1]


def records(archive, source, version, catalogue, counts):
    measures = {}
    for row in archive_rows(archive, "measure_unit"):
        key = row["id"]
        measures[key] = row["name"] if key not in measures else None

    names = {}
    for row in archive_rows(archive, "food"):
        key = row["fdc_id"]
        if key in catalogue:
            names[key] = (row["description"].strip() if key not in names
                          and row["data_type"] == SOURCES[source] else None)

    for row in archive_rows(archive, "food_portion"):
        counts["read"] += 1
        fdc = row["fdc_id"]
        if fdc not in catalogue:
            counts["outside_catalogue"] += 1
            continue
        food_id, name = catalogue[fdc]
        if names.get(fdc) != name:
            counts["identity_mismatch"] += 1
            continue
        if not row["id"].strip():
            counts["missing_id"] += 1
            continue
        try:
            amount, grams = float(row["amount"]), float(row["gram_weight"])
        except (ValueError, TypeError):
            counts["invalid_number"] += 1
            continue
        if not positive(amount) or not positive(grams):
            counts["invalid_number"] += 1
            continue
        measure_id = row["measure_unit_id"]
        measure = measures.get(measure_id)
        description, modifier = row["portion_description"], row["modifier"]
        unit, reason = classify(name, measure_id, measure, description, modifier)
        counts[reason or unit] += 1
        yield dict(food_id=food_id, source=source, version=version, fdc_id=fdc, food_name=name,
                   portion_id=row["id"], amount=amount, measure_unit_id=measure_id, measure_name=measure,
                   portion_description=description, modifier=modifier, gram_weight=grams,
                   unit=unit, rejection_reason=reason)


def import_portions(db, source, path):
    catalogue = {code: (pk, name) for code, pk, name in db.execute(
        select(Food.source_id, Food.id, Food.name).where(Food.source == source))}
    insert = postgresql.insert if db.get_bind().dialect.name == "postgresql" else sqlite.insert
    counts = Counter(inserted=0, duplicates=0)
    with ZipFile(path) as archive:
        version = release(archive, SOURCES[source])
        for batch in batched(records(archive, source, version, catalogue, counts), 60):
            stmt = insert(FoodPortion).values(list(batch)).on_conflict_do_nothing(
                index_elements=["source", "version", "portion_id"]).returning(FoodPortion.id)
            new = len(db.scalars(stmt).all())
            counts["inserted"] += new
            counts["duplicates"] += len(batch) - new
    return dict(counts, version=version)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sr", type=Path)
    parser.add_argument("--foundation", type=Path)
    args = parser.parse_args()
    if not (args.sr or args.foundation):
        parser.error("Choose at least one dated USDA CSV archive.")
    with SessionLocal.begin() as db:
        report = {source: import_portions(db, source, path)
                  for source, path in [("usda_sr", args.sr), ("usda_foundation", args.foundation)] if path}
    print(json.dumps(report, indent=2))
