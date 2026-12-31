"""Stage 3.5 offline target comparison on the frozen E6 calendar."""

import argparse
import csv
import sys

from domain.load import Window, ewma_windows, rolling_windows, trimp
from domain.nutrition import HIGH_RATIO, LOW_RATIO, bmr, targets
from scripts.compare_load import BASE_WEEK, CYCLE, WARMUP

WEIGHT = 78
RESTING = bmr(WEIGHT, 178, 22, "male")
ACTIVITY = 1.55
BASE = "rpe-rolling"
NUTRIENTS = ("energy_kcal", "protein_g", "carb_g")
ORDER = ("deload", "normal", "high")
# (RPE, synthetic average bpm) by zero-based weekday. Other days are scheduled rest.
SESSIONS = {0: (5, 120), 1: (6, 135), 3: (6, 150), 5: (7, 165)}


def heart_loads(rpe_loads, gap):
    for index, load in enumerate(rpe_loads):
        if not load:
            yield 0
            continue
        rpe, average = SESSIONS[index % 7]
        if gap and index == WARMUP + 10:  # D11 only
            average = None
        yield trimp(load / rpe, average, 60, 180, "male")


def rolling_trimp(values):
    # Match the dashboard's exact sum of one-decimal session scores.
    tenths = (None if x is None else round(x * 10) for x in values)
    for window in rolling_windows(tenths):
        yield Window(*(None if x is None else round(x / 10, 1) for x in window))


def band(ratio):
    if ratio is None:
        return None
    if ratio >= HIGH_RATIO:
        return "high"
    if ratio <= LOW_RATIO:
        return "deload"
    return "normal"


def direction(previous, current):
    if previous is None or current is None:
        return None
    if previous == current:
        return "same"
    return "up" if ORDER.index(current) > ORDER.index(previous) else "down"


def compare(gap=False):
    rpe = BASE_WEEK * (WARMUP // 7) + CYCLE
    heart = list(heart_loads(rpe, gap))
    methods = {
        BASE: (rpe, rolling_windows(rpe)),
        "rpe-ewma": (rpe, ewma_windows(rpe)),
        "trimp-rolling": (heart, list(rolling_trimp(heart))),
        "trimp-ewma": (heart, ewma_windows(heart)),
    }
    reference = methods[BASE][1]
    for name, (loads, windows) in methods.items():
        previous = None
        for i in range(WARMUP, len(rpe)):
            ratio = windows[i].ratio
            phase = band(ratio)
            base_ratio = reference[i].ratio
            baseline = targets(WEIGHT, RESTING, ACTIVITY, base_ratio)
            # Do not let an unavailable alternative inherit the fixed target.
            candidate = targets(WEIGHT, RESTING, ACTIVITY, ratio) if ratio is not None else {}
            row = {
                "method": name, "day": i - WARMUP + 1, "load": loads[i],
                "acute": windows[i].acute, "chronic": windows[i].chronic, "ratio": ratio,
                "phase": phase, "base_phase": band(base_ratio),
                "vs_base": direction(band(base_ratio), phase),
                "vs_previous": direction(previous, phase),
            }
            for key in NUTRIENTS:
                row[key] = candidate.get(key)
                row["delta_" + key] = candidate[key] - baseline[key] if candidate else None
            yield row
            previous = phase


def summarise(rows):
    by_method = {}
    for row in rows:
        by_method.setdefault(row["method"], []).append(row)
    for name, group in by_method.items():
        paired = [r for r in group if r["vs_base"] is not None]
        result = {"method": name, "paired": len(paired), "excluded": len(group) - len(paired)}
        for comparison in ("vs_base", "vs_previous"):
            changes = [r[comparison] for r in group]
            result[comparison + "_up"] = changes.count("up")
            result[comparison + "_down"] = changes.count("down")
            result[comparison + "_changed"] = changes.count("up") + changes.count("down")
        for key in NUTRIENTS:
            deltas = [r["delta_" + key] for r in paired]
            result["net_" + key] = sum(deltas) if paired else None
            result["absolute_" + key] = sum(map(abs, deltas)) if paired else None
        yield result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--daily", action="store_true", help="print the individual days as CSV")
    parser.add_argument("--gap", action="store_true", help="omit only the D11 heart-rate reading")
    args = parser.parse_args()
    data = compare(gap=args.gap)
    rows = list(data if args.daily else summarise(data))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
