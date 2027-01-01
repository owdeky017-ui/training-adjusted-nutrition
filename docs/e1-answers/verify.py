"""Audit E1.2 v1 against its sources and protocol. No application or database."""

import csv
import hashlib
import re
import sys
from collections import Counter
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path

HERE = Path(__file__).resolve().parent
ITEMS = {"plantain", "tomato", "piece", "fruit", "berries", "apricot", "raspberries"}
NUMBERS = {"a": "1", "one": "1", "two": "2", "three": "3", "five": "5", "ten": "10", "half": "0.5"}


def rows(name):
    with (HERE / name).open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src, strict=True))


def number(token):
    a, _, b = NUMBERS.get(token, token).partition("/")
    return Decimal(a) / Decimal(b or "1")


def food_name(food):
    return (food["brand_name"] + " " + food["description"]).strip()


def identity(row, name, foods, aliases, outside):
    group = row["food_stratum"]
    key = row["accepted_foods"]
    evidence = row["identity_evidence"]
    keys = re.findall(r"usda_\w+@[\d-]+:\d+", evidence)
    if group == "unknown":
        source = row["text_source"].split()[-1]
        assert name == outside[source]["description"] and not key and not keys
        word = evidence.split('"')[1]
        assert word in re.findall("[a-z]+", name.lower())
        for term in [*aliases, *(food_name(f) for f in foods.values())]:
            assert word not in re.findall("[a-z]+", term.lower())
        assert row["identity"] == "absent"
        return
    assert keys and len(keys) == len(set(keys))
    for k in keys:
        assert k + " " + food_name(foods[k]) in evidence
    if key:
        assert keys == [key] and row["identity"] == "unique" and group != "short"
        if group == "alias":
            assert aliases[name] == key
        elif group == "typo":
            first = evidence.split(".")[0].split()[-1]
            assert re.sub(r"^\w+", first, name) == food_name(foods[key])
            assert name != food_name(foods[key])
        else:
            assert name == food_name(foods[key])
        if group == "brand":
            missing = set(foods[key]["target_ids_present_branded"].split("|")) != {"1003", "1005", "1008"}
            assert missing == ("missing-target" in row["tags"])
    else:
        assert row["identity"] == "ambiguous" and len(keys) >= 2
        if group == "brand":
            assert {k for k, f in foods.items() if f["description"] == name} == set(keys)
            assert len({foods[k]["brand_name"] for k in keys}) == len(keys)
        else:
            assert group in {"short", "typo"}
            family = name if group == "short" else evidence.split(".")[0].split()[-1].lower()
            for k in keys:
                assert set(family.split()) <= set(re.findall("[a-z]+", foods[k]["description"].lower()))


def measure(row, food, portions):
    """Check a transcribed quantity against the cited record, including size and basis."""
    unit = row["unit"]
    key = row["accepted_foods"]
    locator = row["portion_locator"]
    if food["brand_name"]:
        label = food["household_serving_fulltext"]
        count, measure_name = label.lower().split()
        assert measure_name.removesuffix("s") == unit and food["serving_size_unit"] == "g"
        assert locator == f"{key} US GTIN {food['gtin_upc']} branded_food.csv {label}"
        grams = food["serving_size"]
    else:
        ref = portions[locator.split("#")[1].split()[0]]
        assert ref["food_key"] == key and ref["measure_unit_id"] == "9999"
        assert not ref["portion_description"]
        mod = ref["modifier"]
        assert locator.endswith(" unit 9999 " + mod + " / " + food_name(food))
        assert locator.startswith(key + " food_portion.csv #")
        if unit == "item":
            assert mod in ITEMS
        else:
            description = row["quantity_phrase"].split(" ", 1)[1].removeprefix("a ")
            description = description.replace("cups", "cup").replace("slices", "slice").replace("sliced", "slices")
            assert description == mod.replace(",", "")
        count, grams = ref["amount"], ref["gram_weight"]
    assert count == row["portion_amount"] and grams == row["portion_g"]
    assert number(count) > 0 and number(grams) > 0
    return number(grams) / number(count)


def mass(row, food, portions):
    phrase = row["quantity_phrase"]
    unit = row["unit"]
    basis = row["mass_basis"]
    kind = row["amount_stratum"]
    q = row["quantity"]
    ref = row["reference_g"]
    policy = row["policy_g"]
    total = None
    if unit in ("g", "kg"):
        assert kind == {"g": "grams", "kg": "kilograms"}[unit]
        value = phrase.removesuffix(unit).split()[-1]
        assert phrase.endswith(unit)
        total = Decimal(value) * (1000 if unit == "kg" else 1)
        if Decimal("0.1") <= total <= 100000:
            assert basis == "explicit" and q == value
        else:
            assert basis == "invalid" and not q
            total = None
    elif not phrase:
        assert kind == "omitted" and not unit and not q
        assert basis == ("default" if food else "insufficient")
    else:
        amount, *tail = phrase.split()
        assert number(q) == number(amount) > 0
        if tail:
            assert tail[int(tail[0] == "a")] in (unit, unit + "s")
            assert kind in ("general_measure", "specific_portion")
        else:
            assert kind == "bare_count" and unit == "item"
        if basis == "specific":
            assert food and kind != "general_measure"
            total = measure(row, food, portions) * number(q)
        elif basis == "generic":
            assert kind == "general_measure" and unit == "cup" and food["brand_name"]
            assert "cup" not in food["household_serving_fulltext"].lower()
        else:
            assert basis == "insufficient"
            if food:
                refs = [p for p in portions.values() if p["food_key"] == row["accepted_foods"]]
                if unit == "item":
                    assert not any(p["modifier"] in ITEMS for p in refs)
                elif kind == "specific_portion":
                    assert unit == "cup" and len({p["gram_weight"] for p in refs
                                                  if p["modifier"].startswith("cup")}) > 1
                else:
                    assert not any(p["modifier"].startswith(unit) for p in refs)
    if basis != "specific":
        assert not row["portion_amount"] and not row["portion_g"]
    assert bool(row["portion_locator"]) == (basis in {"specific", "generic", "default"})
    assert policy == ("100.0" if basis == "default" else "")
    if total is None:
        assert not ref and bool(row["working"]) == bool(policy)
    else:
        assert Decimal("0.1") <= total <= 100000
        assert ref == str(total.quantize(Decimal("0.1"), rounding=ROUND_HALF_EVEN))
        exact = row["working"].split(" = ")[1].removesuffix(" g")
        assert abs(number(exact) - total) < Decimal("1e-20")


def audit(row, foods, aliases, portions, outside):
    assert None not in row and None not in row.values()
    for field in ("raw_text", "family_note", "reason", "identity_evidence", "review_note"):
        assert row[field].strip()
    assert row["catalogue"] == "FDC-panel-v1" and row["protocol"] == "1.0 @eac81ee"
    assert row["text_source"].startswith("Codex authored 2027-01-01 v1/" + row["sample_id"])
    assert row["review_status"] == "reviewed" and "CX self-check" in row["review_note"]
    text = row["raw_text"]
    if row["quantity_phrase"]:
        prefix = row["quantity_phrase"] + " "
        assert text.startswith(prefix)
        text = text[len(prefix):]
    identity(row, text, foods, aliases, outside)
    food = foods.get(row["accepted_foods"])
    mass(row, food, portions)
    basis = row["mass_basis"]
    if row["identity"] == "absent":
        action = "unresolved"
    elif (not food or row["food_stratum"] == "typo" or basis in ("insufficient", "invalid")
          or (basis == "specific" and not food["brand_name"])):
        action = "ask"
    else:
        action = "auto_save"
    assert row["expected_action"] == action
    assert row["food_assessable"] == ("yes" if food else "no")
    assert row["mass_assessable"] == ("yes" if row["reference_g"] else "no")
    joint = food and row["reference_g"] and action == "auto_save"
    assert row["joint_assessable"] == ("yes" if joint else "no")


def main():
    answers = rows("answers.csv")
    header = (HERE.parent / "e1-annotation-template.csv").read_text(encoding="utf-8-sig").strip().split(",")
    assert len(header) == 29 and list(answers[0]) == header
    assert len(answers) == len({r["sample_id"] for r in answers}) == 400
    assert len({" ".join(r["raw_text"].lower().split()) for r in answers}) == 400
    foods = {f["food_key"]: f for f in rows("catalogue.csv") if f["role"] == "candidate"}
    outside = {f["food_key"]: f for f in rows("catalogue.csv") if f["role"] == "outside"}
    aliases = {a["wording"]: a["food_key"] for a in rows("aliases.csv")}
    portions = {p["id"]: p for p in rows("sr-portions.csv")}
    assert len(foods) == len({food_name(f).lower() for f in foods.values()}) == 181
    assert len(outside) == 40 and len(aliases) == 30 and len(portions) == 287
    assert set(aliases.values()) <= foods.keys() and not outside.keys() & foods.keys()
    for r in answers:
        try:
            audit(r, foods, aliases, portions, outside)
        except Exception:
            print("Check", r["sample_id"], r["raw_text"])
            raise
    print("400 distinct entries, 29 columns. Identity, quantity, evidence, actions and flags checked.")
    for field in ("food_stratum", "amount_stratum", "identity", "mass_basis", "expected_action",
                  "food_assessable", "mass_assessable", "joint_assessable"):
        counts = Counter(r[field] for r in answers)
        print(field, dict(counts))
        if field == "food_stratum":
            assert counts == dict(unknown=40, brand=50, state=60, typo=50, short=40, alias=60, standard=100)
        if field == "amount_stratum":
            assert counts == dict(grams=100, kilograms=40, specific_portion=100,
                                  general_measure=60, bare_count=40, omitted=60)
    lines = (HERE / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    assert {line.split("  ")[1] for line in lines} == {"answers.csv", "aliases.csv", "catalogue.csv", "sr-portions.csv"}
    for line in lines:
        digest, filename = line.split("  ")
        # Canonical LF also verifies a Windows checkout using CRLF.
        assert hashlib.sha256((HERE / filename).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == digest, filename
    print("Frozen files verified (SHA-256, LF).")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without optimisation")
    main()
