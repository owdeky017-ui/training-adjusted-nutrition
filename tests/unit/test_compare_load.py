"""Cross-check E6 with explicit weights and a separate event oracle."""

import csv
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

from scripts.compare_load import classify, compare, summarise


def weighted(loads, span):
    # Closed form: the seed carries the residual weight of all earlier days.
    alpha = Fraction(2, span + 1)
    decay = 1 - alpha
    state = loads[0] * decay ** (len(loads) - 1)
    state += sum(x * alpha * decay**age for age, x in enumerate(reversed(loads[1:])))
    return round(float(7 * state), 1)


def test_all_daily_results_against_explicit_weights():
    week = [300, 240, 0, 360, 0, 420, 0]
    overload = [525, 420, 0, 630, 0, 735, 0]
    series = week * 13 + overload * 2 + [150, 120, 0, 180, 0, 210, 0]
    records = list(compare())
    assert len(records) == 112
    observed = {(row["method"], row["day"]): row for row in records}
    for day in range(1, 29):
        history = series[:84 + day]
        for method, span in [("rolling-7-28", None), ("ewma-7-28", 7),
                             ("ewma-5-28", 5), ("ewma-10-28", 10)]:
            if span is None:
                acute = sum(history[-7:])
                chronic = round(sum(history[-28:]) / 4, 1)
            else:
                acute = weighted(history, span)
                chronic = weighted(history, 28)
            row = observed[method, day]
            assert row["load"] == history[-1]
            assert (row["acute"], row["chronic"]) == (acute, chronic)
            assert row["ratio"] == round(acute / chronic, 2)
    print("All 112 daily loads, pairs and ratios agree with explicit sums and rational weights.")


def test_detector_includes_d0_applies_closed_thresholds_and_rejects_repeats():
    ratios = [1.31, 1.30, 0.8, 0.75, None, 1.4, 1, 1, 1.30, 1.3, 1, 1.32]
    assert list(classify(ratios)) == [
        ("", ""), ("down", "false"), ("", ""), ("", ""), ("", ""),
        ("", ""), ("", ""), ("up", "hit"), ("", ""), ("", ""), ("up", "false"),
    ]


@pytest.mark.parametrize("day,match", [(7, "false"), (14, "hit"), (15, "false")])
def test_up_window_endpoints_and_missed_changes(day, match):
    signals = list(classify([1] * day + [1.3] * (29 - day)))
    assert signals[day - 1] == ("up", match)
    rows = ({"method": "test", "day": d, "signal": s, "match": m}
            for d, (s, m) in enumerate(signals, 1))
    result, = summarise(rows)
    assert result["down_delay"] is None
    if match == "hit":
        assert (result["up_delay"], result["misses"], result["false_alerts"]) == (6, 1, 0)
    else:
        assert (result["up_delay"], result["misses"], result["false_alerts"]) == (None, 2, 1)


def test_schedule_events_and_summary():
    expected = {
        "rolling-7-28": (3, 3, []),
        "ewma-7-28": (1, 2, [11, 13, 15, 18, 20]),
        "ewma-5-28": (0, 1, [3, 5, 11, 13, 15, 18, 20]),
        "ewma-10-28": (5, 4, []),
    }
    rows = list(compare())
    for result in summarise(rows):
        name = result["method"]
        up, down, false_days = expected[name]
        assert result["misses"] == 0
        assert (result["up_delay"], result["down_delay"]) == (up, down)
        assert result["false_alerts"] == len(false_days)
        assert [r["day"] for r in rows if r["method"] == name and r["match"] == "false"] == false_days
        print(result)


@pytest.mark.parametrize("args,size", [([], 4), (["--daily"], 112)])
def test_cli_runs_without_site_packages_or_database(args, size):
    result = subprocess.run(
        [sys.executable, "-S", "-m", "scripts.compare_load", *args],
        cwd=Path(__file__).resolve().parents[2], check=True, text=True, capture_output=True,
    )
    assert len(list(csv.DictReader(result.stdout.splitlines()))) == size
