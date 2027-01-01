"""Reproduce the E1.3 allocation in memory. No application imports or database."""
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
PANEL = HERE.parent / "e1-answers"
SEED = 20270101
SETS = {"development": 3, "calibration": 1, "final_test": 1}
FIELDS = ("food_stratum", "amount_stratum", "expected_action", "identity", "mass_basis")
FLAGS = ("food_assessable", "mass_assessable", "joint_assessable")
# Extra template links across distinct foods. Generic units alone are not links.
TEMPLATES = ("whole total", "canned regular pack", "canned water pack",
             "cooked boiled drained without salt")


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def read_rows(name):
    with (PANEL / name).open(encoding="utf-8", newline="") as src:
        return list(csv.DictReader(src))


def verify_inputs(lock, check_git):
    if lock["seed"] != SEED:
        raise ValueError("Seed mismatch")
    for name, expected in lock["panel"].items():
        if digest((PANEL / name).read_bytes()) != expected:
            raise ValueError(f"Frozen panel changed: {name}")
    if check_git:
        for version in lock["parsers"].values():
            for path, expected in version["files"].items():
                data = subprocess.check_output(["git", "show", version["commit"] + ":" + path], cwd=HERE)
                if digest(data) != expected:
                    raise ValueError(f"Frozen parser changed: {path}")


def normal(text):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


def links(row, aliases):
    raw = normal(row["raw_text"])
    name = row["raw_text"].removeprefix(row["quantity_phrase"] + " ")
    family = row["family_note"].split(" / ")[0]
    # Keep related cultivars, animal species templates and dairy variants together.
    root = family.split(",")[0]
    root = {"limes": "lime", "turnip greens": "turnips", "taro shoots": "taro leaves",
            "radish seeds": "radishes"}.get(root, root)
    yield "concept", normal(root)
    yield "family", normal(family)
    yield "duplicate", raw
    yield "wording", normal(name)
    for template in TEMPLATES:
        if template in raw:
            yield "template", template
    if normal(name) in aliases:
        yield "food", aliases[normal(name)]
    evidence = " ".join(row[k] for k in ("accepted_foods", "identity_evidence", "text_source", "portion_locator"))
    for food in re.findall(r"usda_\w+@[\d-]+:\d+", evidence):
        yield "food", food


def components(rows, aliases):
    """Connect all shared keys before allocating, including indirect links."""
    by_key = defaultdict(set)
    keys = {}
    for sid, row in rows.items():
        keys[sid] = set(links(row, aliases))
        for key in keys[sid]:
            by_key[key].add(sid)
    pending = set(rows)
    groups = {}
    while pending:
        first = min(pending)
        stack, group = [first], set()
        while stack:
            sid = stack.pop()
            if sid in group:
                continue
            group.add(sid)
            for key in keys[sid]:
                stack.extend(by_key[key] - group)
        groups["G" + first[1:]] = sorted(group)
        pending -= group
    return groups


def features(row):
    return Counter(["rows", *(row[k] for k in FIELDS[:2]), row["expected_action"],
                    *(k for k in FLAGS if row[k] == "yes")])


def allocate(rows, groups):
    def rank(key):
        return digest(f"{SEED}/{key}".encode())

    counts = {g: sum((features(rows[i]) for i in members), Counter()) for g, members in groups.items()}
    totals = sum(counts.values(), Counter())
    bins = {s: Counter() for s in SETS}
    assigned = {}

    def cost(s, extra):
        # Weighted squared deviations from 3:1:1, upweight row counts.
        return sum((8 if k == "rows" else 1) * (5 * (bins[s][k] + extra[k]) - n * SETS[s]) ** 2
                   / (n * SETS[s]) for k, n in totals.items())

    order = sorted(groups, key=lambda g: (-len(groups[g]), rank(g)))
    for g in order:
        assigned[g] = min(SETS, key=lambda s: (cost(s, counts[g]) - cost(s, Counter()), rank(g + s)))
        bins[assigned[g]].update(counts[g])
    return {i: (g, assigned[g]) for g in groups for i in groups[g]}


def audit(rows, assignment, aliases):
    if rows.keys() != assignment.keys() or len(rows) != 400:
        raise ValueError("Membership mismatch")
    owners = defaultdict(set)
    for sid, (group, split) in assignment.items():
        if split not in SETS:
            raise ValueError(split)
        for key in links(rows[sid], aliases):
            owners[key].add((group, split))
        owners["group", group].add(split)
    crossed = [key for key, owners_here in owners.items() if len(owners_here) > 1]
    if crossed:
        raise ValueError(f"Cross-group or cross-set leakage: {crossed[:3]}")
    return Counter(k for k, _ in owners)


def render(rows, assignment):
    table = io.StringIO()
    writer = csv.writer(table, lineterminator="\n")
    writer.writerow(["sample_id", "group_id", "split"])
    for sid in sorted(rows):
        writer.writerow([sid, *assignment[sid]])
    stats = {}
    for split in SETS:
        ids = [sid for sid, (_, s) in assignment.items() if s == split]
        sizes = Counter(assignment[i][0] for i in ids)
        stats[split] = dict(rows=len(ids), groups=len(sizes), largest=max(sizes.values()),
                            **{k: dict(Counter(rows[i][k] for i in ids)) for k in FIELDS},
                            **{k: sum(rows[i][k] == "yes" for i in ids) for k in FLAGS})
    return {"membership.csv": table.getvalue(), "distribution.json": json.dumps(stats, indent=2, sort_keys=True) + "\n"}


def reproduce():
    rows = {r["sample_id"]: r for r in read_rows("answers.csv")}
    aliases = {normal(a["wording"]): a["food_key"] for a in read_rows("aliases.csv")}
    groups = components(rows, aliases)
    assignment = allocate(rows, groups)
    print("Distinct keys with no leakage:", dict(sorted(audit(rows, assignment, aliases).items())))
    return render(rows, assignment)


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--git"]):
        sys.exit("Usage: python split.py [--git]")
    lock = json.loads((HERE / "freeze.json").read_text())
    verify_inputs(lock, "--git" in sys.argv)
    for filename, result in reproduce().items():
        if result != (HERE / filename).read_text(encoding="utf-8") or digest(result.encode()) != lock["outputs"][filename]:
            sys.exit("Allocation mismatch: " + filename)
    print("400 assignments, distribution and panel verified.", "Parser blobs verified." if "--git" in sys.argv else "")
