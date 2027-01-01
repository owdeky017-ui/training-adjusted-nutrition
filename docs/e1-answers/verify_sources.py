"""Reconcile the frozen source extracts with the two original FDC CSV releases."""

import csv
import hashlib
import io
import sys
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
RELEASES = {
    "sr": ("sr_legacy_food", "2018-04", "b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0"),
    "branded": ("branded_food", "2025-04-24", "a870f303ac28d837d516c6f3a7a98dce19b52279ca45ca6143c0c2e01bf51de1"),
}


def read(name):
    with (HERE / name).open(encoding="utf-8", newline="") as src:
        return list(csv.DictReader(src))


def records(archive, path, ids=None):
    with archive.open(path + ".csv") as stream:
        table = csv.reader(io.TextIOWrapper(stream, encoding="utf-8-sig", newline=""))
        header = next(table)
        column = header.index("fdc_id") if ids is not None else None
        for fields in table:
            if column is None or fields[column] in ids:
                yield dict(zip(header, fields, strict=True))


def reconcile(folder, name):
    kind, edition, digest = RELEASES[name]
    path = folder / (name + ".zip")
    with path.open("rb") as src:
        assert hashlib.file_digest(src, "sha256").hexdigest() == digest, path
    prefix = f"usda_{name}@{edition}:"
    foods = {r["food_key"].removeprefix(prefix): r for r in read("catalogue.csv")
             if r["food_key"].startswith(prefix)}
    assert len(foods) == (171 if name == "sr" else 50)
    base = f"FoodData_Central_{kind}_csv_{edition}/"
    with ZipFile(path) as archive:
        def table(file, ids=foods):
            return records(archive, base + file, ids)

        seen = set()
        for row in table("food"):
            key = row["fdc_id"]
            assert key not in seen and row["data_type"] == kind, key
            assert row["description"] == foods[key]["description"], key
            seen.add(key)
        assert seen == foods.keys()
        print(f"{name} {edition} SHA-256 and {len(seen)} food identities verified", flush=True)

        if name == "sr":
            units = {r["id"]: r["name"] for r in table("measure_unit", None)}
            assert units["9999"] == "undetermined"
            snapshot = read("sr-portions.csv")
            candidates = {k for k, r in foods.items() if r["role"] == "candidate"}
            original = []
            for row in table("food_portion", candidates):
                original.append({field: prefix + row["fdc_id"] if field == "food_key" else row[field]
                                 for field in snapshot[0]})
            assert sorted(original, key=lambda x: x["id"]) == sorted(snapshot, key=lambda x: x["id"])
            print(f"SR full portion inventory verified for {len(candidates)} foods ({len(snapshot)} rows)")
            return

        seen.clear()
        for row in table("branded_food"):
            key = row["fdc_id"]
            assert key not in seen
            for field in ("brand_name", "gtin_upc", "market_country", "household_serving_fulltext",
                          "serving_size", "serving_size_unit"):
                assert row[field] == foods[key][field], (key, field)
            seen.add(key)
        assert seen == foods.keys()
        print(f"{len(seen)} US brand, code and label records verified", flush=True)
        targets = {"1003": ("Protein", "G"), "1005": ("Carbohydrate, by difference", "G"),
                   "1008": ("Energy", "KCAL")}
        for row in table("nutrient", None):
            if row["id"] in targets:
                assert targets[row["id"]] == (row["name"], row["unit_name"])
        present = defaultdict(set)
        for row in table("food_nutrient"):
            if row["nutrient_id"] in targets and row["amount"].strip():
                present[row["fdc_id"]].add(row["nutrient_id"])
        for key, food in foods.items():
            assert "|".join(sorted(present[key])) == food["target_ids_present_branded"], key
        print("Branded target availability verified across food_nutrient.csv")


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        sys.exit("Run python -B -S verify_sources.py ARCHIVE_FOLDER without optimisation")
    csv.field_size_limit(2**24)
    for source in RELEASES:
        reconcile(Path(sys.argv[1]), source)
