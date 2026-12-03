"""Import real food-composition records from the USDA FoodData Central API.

Fetches Foundation Foods and SR Legacy separately, extracts per-100g
macronutrients (filtering out kJ energy entries), and inserts complete
records into data/fyp.db without overwriting existing rows.
"""

import json
import os
from pathlib import Path
import sqlite3
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from domain.resolver import norm

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "data" / "fyp.db"
API_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"

DATASETS = [
    ("usda_foundation", "Foundation"),
    ("usda_sr", "SR Legacy"),
]


def _extract_macros(food):
    """Return (kcal, protein_g, carb_g, fat_g) per 100g, or None if incomplete."""
    kcal = protein = carb = fat = None
    for item in food.get("foodNutrients", []):
        num = str(item.get("nutrientNumber", ""))
        unit = str(item.get("unitName", "")).upper()
        val = item.get("value")
        if val is None:
            continue

        if num == "208" and unit == "KCAL":
            kcal = float(val)
        elif num in ("957", "958") and unit == "KCAL" and kcal is None:
            kcal = float(val)
        elif num == "203" and unit == "G":
            protein = float(val)
        elif num == "205" and unit == "G":
            carb = float(val)
        elif num == "204" and unit == "G":
            fat = float(val)

    if None in (kcal, protein, carb, fat):
        return None
    return round(kcal, 1), round(protein, 1), round(carb, 1), round(fat, 1)


def fetch_page(data_type, api_key, page_size=100, page_number=1):
    """Fetch one page of USDA FoodData Central records."""
    params = urlencode(
        {
            "api_key": api_key,
            "dataType": data_type,
            "pageSize": page_size,
            "pageNumber": page_number,
        }
    )
    req = Request(
        f"{API_URL}?{params}",
        headers={"User-Agent": "nci-fyp-nutrition/1.0"},
    )
    with urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("foods", [])


def import_foods(page_size=100):
    """Fetch Foundation and SR Legacy foods and store complete rows in SQLite."""
    if not DB.exists():
        raise FileNotFoundError("data/fyp.db not found. Run python -m scripts.seed_demo first.")

    api_key = os.environ.get("USDA_API_KEY", "DEMO_KEY")
    conn = sqlite3.connect(DB)
    conn.execute("PRAGMA foreign_keys = ON")

    fetched = 0
    inserted = 0
    skipped_incomplete = 0

    try:
        for source_tag, data_type in DATASETS:
            foods = fetch_page(data_type, api_key, page_size=page_size)
            fetched += len(foods)

            for food in foods:
                macros = _extract_macros(food)
                if macros is None:
                    skipped_incomplete += 1
                    continue

                kcal, protein, carb, fat = macros
                name = food.get("description", "").strip()
                name_norm = norm(name)
                if not name_norm:
                    skipped_incomplete += 1
                    continue

                cur = conn.execute(
                    "INSERT OR IGNORE INTO foods "
                    "(source, source_id, name, name_norm, kcal_100g, protein_100g, "
                    "carb_100g, fat_100g, serving_g, serving_label) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        source_tag,
                        str(food["fdcId"]),
                        name,
                        name_norm,
                        kcal,
                        protein,
                        carb,
                        fat,
                        100.0,
                        "100 g",
                    ),
                )
                if cur.rowcount == 1:
                    inserted += 1

        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0]
        print(
            f"fetched={fetched}, inserted={inserted}, "
            f"skipped_incomplete={skipped_incomplete}, total_foods={total}"
        )
    finally:
        conn.close()


def main():
    """Run the USDA API import with clear network error reporting."""
    try:
        import_foods(page_size=100)
    except HTTPError as exc:
        print(f"USDA API HTTP error: {exc.code} {exc.reason}")
    except URLError as exc:
        print(f"Network error: {exc.reason}")


main()