"""Conservative interpretation of USDA portion records. Never infer a density or net weight."""
import math
import re

SOURCES = {"usda_sr": "sr_legacy_food", "usda_foundation": "foundation_food"}
UNITS = {"medium", "cup", "can", "slice"}
# Only a leading measure counts. For example, "medium slice" is not a whole medium item.
_MEASURE = re.compile(r"^(medium|cups?|cans?|slices?)(?=$|[,;(]|\s+\()", re.I)


def classify(food, measure_id, measure, description, modifier):
    texts = [s.strip().lower() for s in (description, modifier) if s.strip()]
    if not measure or not measure.strip():
        return None, "missing_measure"
    if measure_id == "9999":
        units = {m[1].removesuffix("s") for text in texts if (m := _MEASURE.match(text))}
        if len(units) != 1:
            return None, "ambiguous_measure" if units else "undetermined_measure"
        unit, = units
    else:
        unit = measure.strip().lower().removesuffix("s")
        if unit not in UNITS:
            return None, "unsupported_measure"
    if unit == "can":
        name = food.lower()
        contents = " ".join(texts)
        drained = re.search(r"\bdrained\b", name) and not re.search(r"\bnot drained\b", name)
        if drained and any(x in contents for x in ("total can", "undrained", "not drained", "with liquid")):
            return unit, "state_conflict"
        if not drained and "drained" in contents:
            return unit, "unverified_state"
        if not drained and "total can" not in contents and "solids and liquids" not in name:
            return unit, "unverified_state"
    return unit, None


def positive(value):
    return value is not None and math.isfinite(value) and value > 0


def convert(food, ref, count, unit):
    if (ref.rejection_reason or ref.unit != unit or unit not in UNITS
            or (food.id, food.source, food.source_id, food.name) !=
            (ref.food_id, ref.source, ref.fdc_id, ref.food_name)
            or not all(positive(v) for v in (count, ref.gram_weight, ref.amount))):
        return None
    grams = count * ref.gram_weight / ref.amount
    return grams if positive(grams) else None


def citation(ref, count):
    label = " ".join(filter(None, [ref.portion_description, ref.modifier]))
    if ref.measure_unit_id != "9999":
        label = f"{ref.measure_name} {label}".strip()
    return (f"{label} · {count:g} × {ref.gram_weight:g} g / {ref.amount:g} · "
            f"{ref.source} {ref.version} · FDC {ref.fdc_id} · portion {ref.portion_id}")
