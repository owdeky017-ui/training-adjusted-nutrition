import math
import re

from rapidfuzz import fuzz, process
from sqlalchemy import func, select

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

IDENTIFICATION = {
    "exact": "Standard name",
    "alias": "Alias",
    "suggestion": "Similar name",
    "confirmed": "User confirmed",
    "unresolved": "Unresolved",
}
WEIGHT_SOURCES = {
    "explicit": "Entered weight",
    "portion": "Portion estimate",
    "serving": "Default serving",
    "fallback": "100 g fallback",
    "manual": "Edited weight",
}
NUTRIENTS = {"kcal": "energy", "protein_g": "protein", "carb_g": "carbohydrate", "fat_g": "fat"}


def describe_food(record):
    """Describe saved evidence without recomputing a past decision or assigning a probability."""
    missing = [label for field, label in NUTRIENTS.items() if record[field] is None]
    weight = WEIGHT_SOURCES.get(record["portion_source"], "Not recorded")
    return {
        "identification": IDENTIFICATION.get(record["method"], "Not recorded"),
        "weight_source": weight if record["quantity_g"] is not None else "No weight",
        "available": len(NUTRIENTS) - len(missing),
        "total": len(NUTRIENTS),
        "missing": missing,
    }


def food_result(record):
    # The deprecated response field stays null for clients that expect it.
    return dict(record, confidence=None, evidence=describe_food(record))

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


SUGGESTION_CUTOFF = 78
MAX_DIRECT_MATCHES = 20


def _matches(session, key, fuzzy):
    if not key:
        return [], "unresolved"
    exact = session.scalars(
        select(Food).where(Food.name_norm == key).order_by(Food.id).limit(MAX_DIRECT_MATCHES)
    ).all()
    if exact:
        return exact, "exact"
    aliases = session.scalars(
        select(Food).join(FoodAlias).where(FoodAlias.alias_norm == key)
        .order_by(Food.id).limit(MAX_DIRECT_MATCHES)
    ).all()
    if aliases:
        return aliases, "alias"
    if not fuzzy or len(key) < 4:
        return [], "unresolved"

    # fuzz.ratio cannot exceed 200 * min(a, b) / (a + b) for lengths a, b.
    # Include both boundary lengths. Revisit these bounds if the scorer changes.
    min_len = math.ceil(len(key) * SUGGESTION_CUTOFF / (200 - SUGGESTION_CUTOFF))
    max_len = len(key) * (200 - SUGGESTION_CUTOFF) // SUGGESTION_CUTOFF
    labels = select(Food.id, Food.name_norm).where(
        func.length(Food.name_norm).between(min_len, max_len)
    ).union_all(
        select(FoodAlias.food_id, FoodAlias.alias_norm).where(
            func.length(FoodAlias.alias_norm).between(min_len, max_len)
        )
    )
    names = session.execute(labels.order_by("id")).all()
    ranked = process.extract(key, [name for _, name in names], scorer=fuzz.ratio,
                             score_cutoff=SUGGESTION_CUTOFF, limit=9)
    ids = list(dict.fromkeys(names[index][0] for _, _, index in ranked))[:3]
    if not ids:
        return [], "unresolved"
    foods = {f.id: f for f in session.scalars(select(Food).where(Food.id.in_(ids)))}
    return [foods[i] for i in ids if i in foods], "suggestion"


def _entry(raw_text, key, row, method, quantity, portion, *, reviewed_grams=None):
    if row is None:
        return food_result(dict(
            raw_text=raw_text, matched_key=key, food_id=None, name=None, brand=None,
            quantity_g=None, kcal=None, protein_g=None, carb_g=None, fat_g=None,
            method="unresolved", portion_source=None,
        ))
    if quantity is not None:
        grams, source = quantity, "explicit"
    elif portion is not None:
        grams, source = portion, "portion"
    elif row.serving_g:
        grams, source = row.serving_g, "serving"
    else:
        grams, source = 100.0, "fallback"

    if reviewed_grams is not None and reviewed_grams != round(grams, 1):
        grams, source = reviewed_grams, "manual"

    def scaled(value):
        return None if value is None else round(value * (grams / 100.0), 1)

    return food_result(dict(
        raw_text=raw_text, matched_key=key, food_id=row.id, name=row.name,
        brand=row.brand, quantity_g=round(grams, 1),
        kcal=scaled(row.kcal_100g), protein_g=scaled(row.protein_100g),
        carb_g=scaled(row.carb_100g), fat_g=scaled(row.fat_100g),
        method=method, portion_source=source,
    ))


def _parse(raw_text):
    qty, rest = parse_quantity(raw_text)
    portion = None
    if qty is None:
        portion, rest = strip_portion(rest)
    return qty, portion, norm(rest)


def preview(session, raw_text, *, fuzzy=True):
    qty, portion, key = _parse(raw_text)
    rows, method = _matches(session, key, fuzzy)
    candidates = [_entry(raw_text, key, row, method, qty, portion) for row in rows]
    needs_confirmation = len(rows) > 1 or method == "suggestion"
    unknown = _entry(raw_text, key, None, "unresolved", None, None)
    entry = candidates[0] if candidates and not needs_confirmation else unknown
    return dict(entry=entry, candidates=candidates, needs_confirmation=needs_confirmation)


def resolve(session, raw_text):
    return preview(session, raw_text, fuzzy=False)["entry"]


class ConfirmFood(ValueError):
    """The proposed food is ambiguous or has changed since preview."""


def select_entry(session, raw_text, food_id=None, quantity_g=None, unresolved=False, *, fuzzy=True):
    """Record the identification decision separately from the weight source."""
    if unresolved:
        return _entry(raw_text, _parse(raw_text)[2], None, "unresolved", None, None)
    if food_id is None:
        options = preview(session, raw_text, fuzzy=fuzzy)
        if options["needs_confirmation"]:
            raise ConfirmFood("Review the suggested foods before logging this entry.")
        return options["entry"]

    # A user can choose a duplicate or correct a typo. Check the selected label
    # without fetching the catalogue again or accepting an unrelated ID.
    qty, portion, key = _parse(raw_text)
    row = session.get(Food, food_id)
    if row is None:
        raise ConfirmFood("Food is no longer available.")
    direct, _ = _matches(session, key, fuzzy=False)
    if direct:
        relevant = any(candidate.id == food_id for candidate in direct)
    elif fuzzy and len(key) >= 4:
        aliases = session.scalars(select(FoodAlias.alias_norm).where(FoodAlias.food_id == food_id))
        relevant = any(fuzz.ratio(key, label) >= SUGGESTION_CUTOFF for label in [row.name_norm, *aliases])
    else:
        relevant = False
    if not relevant:
        raise ConfirmFood("Food choices changed. Review the entry again.")
    return _entry(raw_text, key, row, "confirmed", qty, portion, reviewed_grams=quantity_g)


def log_food(session, user_id, raw_text, logged_at, **selection):
    """Stage an entry. The caller owns the transaction."""
    result = select_entry(session, raw_text, **selection)
    session.add(FoodLog(
        user_id=user_id, logged_at=logged_at, raw_text=raw_text,
        food_id=result["food_id"], quantity_g=result["quantity_g"],
        kcal=result["kcal"], protein_g=result["protein_g"], carb_g=result["carb_g"],
        fat_g=result["fat_g"], method=result["method"], portion_source=result["portion_source"],
    ))
    return result
