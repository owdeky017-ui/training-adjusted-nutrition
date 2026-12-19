import re

from sqlalchemy import select

from models import Food, FoodAlias, FoodLog


PORTION_WORDS = {
    "slice": 38, "slices": 38,
    "bowl": 250, "bowls": 250,
    "cup": 240, "cups": 240,
    "glass": 250, "glasses": 250,
    "piece": 100, "pieces": 100,
    "handful": 30, "handfuls": 30,
    "scoop": 30, "scoops": 30,
    "tbsp": 15, "tablespoon": 15, "tablespoons": 15,
    "tsp": 5, "teaspoon": 5, "teaspoons": 5,
}

NUMBER_WORDS = {
    "a": 1.0, "an": 1.0, "one": 1.0, "two": 2.0, "three": 3.0,
    "four": 4.0, "five": 5.0, "six": 6.0, "seven": 7.0,
    "eight": 8.0, "nine": 9.0, "ten": 10.0, "half": 0.5,
}

CONFIDENCE = {
    ("exact", "explicit"): 0.95,
    ("exact", "serving"): 0.85,
    ("exact", "portion"): 0.70,
    ("alias", "explicit"): 0.88,
    ("alias", "serving"): 0.75,
    ("alias", "portion"): 0.62,
}

_PORTION_RE = re.compile(
    r"^\s*(?P<num>\d+(?:\.\d+)?|[a-z]+)\s+(?P<unit>[a-z]+)(?:\s+of)?\s+(?P<rest>.+)$",
    re.I,
)


def norm(text):
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_quantity(text):
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(kg|g|grams?)\s+(.+)$", text, re.I)
    if not m:
        return None, text
    value = float(m.group(1))
    if m.group(2).lower() == "kg":
        value = value * 1000
    return value, m.group(3)


def strip_portion(text):
    m = _PORTION_RE.match(text)
    if not m:
        return None, text

    num_raw = m.group("num").lower()
    unit = m.group("unit").lower()

    if num_raw in NUMBER_WORDS:
        count = NUMBER_WORDS[num_raw]
    else:
        try:
            count = float(num_raw)
        except ValueError:
            return None, text

    if unit not in PORTION_WORDS:
        return None, text

    return count * PORTION_WORDS[unit], m.group("rest")


def _lookup(session, key):
    food = session.scalar(select(Food).where(Food.name_norm == key).limit(1))
    if food is not None:
        return food, "exact"

    food = session.scalar(
        select(Food).join(FoodAlias).where(FoodAlias.alias_norm == key).limit(1)
    )
    if food is not None:
        return food, "alias"
    return None, "unresolved"


def resolve(session, raw_text):
    qty, rest = parse_quantity(raw_text)

    portion_g = None
    if qty is None:
        portion_g, rest = strip_portion(rest)

    key = norm(rest)
    row, method = _lookup(session, key)

    if row is None:
        return {
            "raw_text": raw_text,
            "matched_key": key,
            "food_id": None,
            "name": None,
            "quantity_g": None,
            "kcal": None,
            "protein_g": None,
            "carb_g": None,
            "fat_g": None,
            "confidence": 0.0,
            "method": "unresolved",
            "portion_source": None,
        }

    serving_g = row.serving_g

    if qty is not None:
        grams, source = qty, "explicit"
    elif portion_g is not None:
        grams, source = portion_g, "portion"
    elif serving_g is not None:
        grams, source = serving_g, "serving"
    else:
        grams, source = 100.0, "serving"

    confidence = CONFIDENCE.get((method, source), 0.5)
    factor = grams / 100.0

    def scaled(value):
        return None if value is None else round(value * factor, 1)

    return {
        "raw_text": raw_text,
        "matched_key": key,
        "food_id": row.id,
        "name": row.name,
        "quantity_g": round(grams, 1),
        "kcal": scaled(row.kcal_100g),
        "protein_g": scaled(row.protein_100g),
        "carb_g": scaled(row.carb_100g),
        "fat_g": scaled(row.fat_100g),
        "confidence": confidence,
        "method": method,
        "portion_source": source,
    }


def log_food(session, user_id, raw_text, logged_at):
    """Stage an entry. The caller owns the transaction."""
    result = resolve(session, raw_text)
    session.add(FoodLog(
        user_id=user_id, logged_at=logged_at, raw_text=raw_text,
        food_id=result["food_id"], quantity_g=result["quantity_g"],
        kcal=result["kcal"], protein_g=result["protein_g"], carb_g=result["carb_g"],
        fat_g=result["fat_g"], confidence=result["confidence"], method=result["method"],
    ))
    return result
