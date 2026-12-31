"""Replay the fixed E6 basketball schedule. See docs/e6-protocol.md."""

import argparse
import csv
import sys

from domain.load import ewma_windows, rolling_windows

BASE_WEEK = (300, 240, 0, 360, 0, 420, 0)
WARMUP = 84
CYCLE = tuple(load * scale for scale in (1, 1.75, 1.75, 0.5) for load in BASE_WEEK)
CHANGES = {"up": 8, "down": 22}


def signal(previous, current):
    """Count entries once, with the thresholds frozen in the protocol."""
    if previous is None or current is None:
        return ""
    if previous < 1.30 <= current:
        return "up"
    if previous > 0.80 >= current:
        return "down"
    return ""


def classify(ratios):
    """The first ratio is D0. Yield a signal and its match for each later day."""
    matched = set()
    for day, (previous, current) in enumerate(zip(ratios, ratios[1:]), 1):
        direction = signal(previous, current)
        if not direction:
            yield "", ""
            continue
        start = CHANGES[direction]
        if direction not in matched and start <= day < start + 7:
            matched.add(direction)
            yield direction, "hit"
        else:
            yield direction, "false"


def compare():
    """Both primary methods and the two pre-specified sensitivity runs."""
    daily = BASE_WEEK * (WARMUP // 7) + CYCLE
    methods = {"rolling-7-28": rolling_windows(daily)}
    for span in (7, 5, 10):
        methods[f"ewma-{span}-28"] = ewma_windows(daily, acute_days=span)

    for name, windows in methods.items():
        ratios = [w.ratio for w in windows[WARMUP - 1:]]
        for day, (direction, match) in enumerate(classify(ratios), 1):
            window = windows[WARMUP + day - 1]
            yield {
                "method": name, "day": day, "load": CYCLE[day - 1],
                "acute": window.acute, "chronic": window.chronic,
                "ratio": window.ratio, "previous": ratios[day - 1],
                "signal": direction, "match": match,
            }


def summarise(rows):
    results = {}
    for row in rows:
        name = row["method"]
        if name not in results:
            results[name] = {
                "method": name, "up_delay": None, "down_delay": None,
                "misses": len(CHANGES), "false_alerts": 0,
            }
        result = results[name]
        if row["match"] == "hit":
            direction = row["signal"]
            result[direction + "_delay"] = row["day"] - CHANGES[direction]
            result["misses"] -= 1
        elif row["match"] == "false":
            result["false_alerts"] += 1
    return list(results.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--daily", action="store_true", help="show daily rows instead of event counts")
    args = parser.parse_args()
    rows = list(compare()) if args.daily else summarise(compare())
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
