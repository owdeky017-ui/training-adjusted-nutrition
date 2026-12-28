import math
import re

from rapidfuzz import fuzz, process
from sqlalchemy import func, select

from domain.deviation import TARGET_NUTRIENTS
from models import Food, FoodAlias, FoodLog


MIN_GRAMS, MAX_GRAMS = 0.1, 100_000
WEIGHT_GUIDANCE = f"Enter a weight from {MIN_GRAMS} to {MAX_GRAMS:,} g."

GENERIC_GRAMS = {
    "slice": 38, "bowl": 250, "cup": 240, "glass": 250, "piece": 100,
    "handful": 30, "scoop": 30, "tbsp": 15, "tsp": 5,
}
# These measures only have a weight when the selected food supplies one.
LABEL_ONLY_UNITS = {"can", "pot", "fillet", "breast", "serving", "medium", "egg"}
UNIT_ALIASES = {
    "slices": "slice", "bowls": "bowl", "cups": "cup", "glasses": "glass",
    "pieces": "piece", "handfuls": "handful", "scoops": "scoop",
    "tablespoon": "tbsp", "tablespoons": "tbsp", "teaspoon": "tsp", "teaspoons": "tsp",
    "cans": "can", "pots": "pot", "fillets": "fillet", "breasts": "breast",
    "servings": "serving", "eggs": "egg",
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
    "food_portion": "Food-specific portion",
    "item_count": "Estimated by item count",
    "portion": "Portion estimate",
    "serving": "Default serving",
    "fallback": "100 g fallback",
    "manual": "Edited weight",
}
NUTRIENTS = {**TARGET_NUTRIENTS, "fat_g": "fat"}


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
        "missing_targets": [name for name in missing if name in TARGET_NUTRIENTS.values()],
    }


def food_result(record):
    # The deprecated response field stays null for clients that expect it.
    return dict(record, confidence=None, evidence=describe_food(record))

_WEIGHT_RE = re.compile(r"^\s*([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(kg|grams?|g)\s+(.+)$", re.I)
_COUNT_RE = re.compile(r"([+-]?(?:\d+(?:\.\d+)?|\.\d+)|[a-z]+)\s+(?:an?\s+)?([a-z].*)", re.I)
_PORTION_RE = re.compile(
    r"(?P<num>\d+(?:\.\d+)?|[a-z]+)\s+(?:an?\s+)?(?P<unit>[a-z]+)(?:\s+(?:of\s+)?(?P<rest>.+))?",
    re.I,
)


def norm(text):
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_quantity(text):
    m = _WEIGHT_RE.match(text)
    if not m:
        return None, text
    value = float(m.group(1))
    if m.group(2).lower() == "kg":
        value = value * 1000
    if not MIN_GRAMS <= value <= MAX_GRAMS:
        return None, text
    return value, m.group(3)


def _measure(text):
    """Parse the same count and unit in user text and in stored serving labels."""
    m = _PORTION_RE.fullmatch(text.strip())
    if not m:
        return None
    number = m["num"].lower()
    count = NUMBER_WORDS.get(number) if number.isalpha() else float(number)
    unit = m["unit"].lower()
    unit = UNIT_ALIASES.get(unit, unit)
    # The label "1 egg" defines a serving. In "3 egg whites", egg belongs to the name.
    if (count is None or (unit not in GENERIC_GRAMS and unit not in LABEL_ONLY_UNITS)
            or (unit == "egg" and m["rest"])):
        return None
    return count, unit, m["rest"]


def _portion_weight(row, portion):
    count, unit = portion
    serving = _measure(row.serving_label or "")
    if serving and row.serving_g and row.serving_g > 0:
        reference_count, reference_unit, rest = serving
        if reference_count > 0 and not rest:
            if reference_unit == unit:
                return count * row.serving_g / reference_count, "food_portion"
            # A bare count means individual items, never bowls, packages or default servings.
            if unit == "item" and reference_unit in {"medium", "egg", "piece", "breast", "fillet"}:
                return count * row.serving_g / reference_count, "item_count"
    if unit in GENERIC_GRAMS:
        return count * GENERIC_GRAMS[unit], "portion"
    return None


def _has_serving(row):
    # Older USDA API imports copied the per-100 g basis into the serving fields.
    placeholder = (row.source in {"usda_sr", "usda_foundation"}
                   and row.serving_g == 100 and row.serving_label == "100 g")
    return row.serving_g is not None and row.serving_g > 0 and not placeholder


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
        converted = _portion_weight(row, portion)
        if converted is None:
            if portion[1] != "item":
                return None
            if reviewed_grams is None:
                # A selectable food with no guessed weight. Only a reviewed total can be saved.
                return food_result(dict(
                    raw_text=raw_text, matched_key=key, food_id=row.id, name=row.name, brand=row.brand,
                    quantity_g=None, kcal=None, protein_g=None, carb_g=None, fat_g=None,
                    method=method, portion_source=None,
                ))
            grams, source = reviewed_grams, "manual"
        else:
            grams, source = converted
    elif _has_serving(row):
        grams, source = row.serving_g, "serving"
    else:
        grams, source = 100.0, "fallback"

    # Validate both values before rounding, even if they look identical on screen.
    if not MIN_GRAMS <= grams <= MAX_GRAMS:
        return None
    if reviewed_grams is not None:
        if not MIN_GRAMS <= reviewed_grams <= MAX_GRAMS:
            return None
        if round(reviewed_grams, 1) != round(grams, 1):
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


def _parse(session, raw_text):
    qty, rest = parse_quantity(raw_text)
    portion = None
    if qty is None:
        # Never turn an invalid explicit weight into a fuzzy or default serving.
        if _WEIGHT_RE.match(rest):
            return None, None, None
        measure = _measure(rest)
        if measure and measure[2]:
            count, unit, rest = measure
            portion = (count, unit)
        elif match := _COUNT_RE.fullmatch(rest.strip()):
            number, food = match.groups()
            count = NUMBER_WORDS.get(number.lower()) if number.isalpha() else float(number)
            if count is not None:
                # Preserve actual product names such as "7 Up" before stripping a count.
                if _matches(session, norm(rest), fuzzy=False)[0]:
                    return None, None, norm(rest)
                if count <= 0:
                    return None, None, None
                portion, rest = (count, "item"), food
    return qty, portion, norm(rest)


def preview(session, raw_text, *, fuzzy=True):
    qty, portion, key = _parse(session, raw_text)
    rows, method = _matches(session, key, fuzzy)
    candidates = [_entry(raw_text, key, row, method, qty, portion) for row in rows]
    # Never substitute a different unit or a default for an unsupported portion.
    candidates = [item for item in candidates if item is not None]
    needs_confirmation = bool(candidates) and (
        len(rows) > 1 or method == "suggestion" or candidates[0]["quantity_g"] is None
    )
    unknown = _entry(raw_text, key, None, "unresolved", None, None)
    entry = candidates[0] if candidates and not needs_confirmation else unknown
    result = dict(entry=entry, candidates=candidates, needs_confirmation=needs_confirmation)
    if key is None:
        result["notice"] = WEIGHT_GUIDANCE
    elif rows and not candidates:
        result["notice"] = "No usable weight for this portion. " + WEIGHT_GUIDANCE
    elif portion and not rows:
        result["notice"] = "Try a more specific food name with a weight in grams."
    return result


def resolve(session, raw_text):
    return preview(session, raw_text, fuzzy=False)["entry"]


class ConfirmFood(ValueError):
    """The proposed food is ambiguous or has changed since preview."""


def select_entry(session, raw_text, food_id=None, quantity_g=None, unresolved=False, *, fuzzy=True):
    """Record the identification decision separately from the weight source."""
    if unresolved:
        return _entry(raw_text, _parse(session, raw_text)[2], None, "unresolved", None, None)
    if food_id is None:
        options = preview(session, raw_text, fuzzy=fuzzy)
        if options["needs_confirmation"]:
            raise ConfirmFood("Review the suggested foods before logging this entry.")
        return options["entry"]

    # A user can choose a duplicate or correct a typo. Check the selected label
    # without fetching the catalogue again or accepting an unrelated ID.
    qty, portion, key = _parse(session, raw_text)
    if key is None:
        raise ConfirmFood(WEIGHT_GUIDANCE)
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
    entry = _entry(raw_text, key, row, "confirmed", qty, portion, reviewed_grams=quantity_g)
    if entry is None or entry["quantity_g"] is None:
        raise ConfirmFood("No weight for this portion. Enter the weight in grams.")
    return entry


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
