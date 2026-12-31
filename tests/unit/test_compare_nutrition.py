"""Stage 3.5. Independent daily arithmetic and comparison semantics."""

import csv
import subprocess
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

from scripts.compare_nutrition import compare, direction, summarise

TRIPLES = {"deload": (2494, 125, 234), "normal": (2771, 125, 390), "high": (3048, 156, 468)}
FIELDS = ("energy_kcal", "protein_g", "carb_g")


def independent_inputs():
    # Literal daily workloads. Expand the heart-rate equation in decimal arithmetic.
    rpe = [300, 240, 0, 360, 0, 420, 0] * 13 + [525, 420, 0, 630, 0, 735, 0] * 2
    rpe += [150, 120, 0, 180, 0, 210, 0]
    heart = []
    for scale in [1] * 13 + [1.75, 1.75, 0.5]:
        for minutes, reserve in [(60, .5), (40, .625), (0, 0), (60, .75), (0, 0), (60, .875), (0, 0)]:
            product = D(minutes * scale) * D(reserve) * D("0.64") * (D("1.92") * D(reserve)).exp()
            heart.append(round(product, 1))
    return rpe, heart


def expanded(data, days):
    alpha = D(2) / (days + 1)
    q = 1 - alpha
    series = sum(x * alpha * q**i for i, x in enumerate(reversed(data[1:])))
    return round(float(7 * (data[0] * q**(len(data) - 1) + series)), 1)


def test_all_combinations_against_direct_sums_and_expanded_decay():
    rpe, heart = independent_inputs()
    records = list(compare())
    assert len(records) == 112
    lookup = {(row["method"], row["day"]): row for row in records}
    previous = {}
    for day in range(1, 29):
        for name, inputs in [("rpe-rolling", rpe), ("rpe-ewma", rpe),
                             ("trimp-rolling", heart), ("trimp-ewma", heart)]:
            row = lookup[name, day]
            values = inputs[:84 + day]
            assert row["load"] == float(values[-1])
            if name.endswith("rolling"):
                a, c = float(sum(values[-7:])), round(float(sum(values[-28:]) / 4), 1)
            else:
                a, c = expanded(values, 7), expanded(values, 28)
            ratio = round(a / c, 2)
            assert (row["acute"], row["chronic"], row["ratio"]) == (a, c, ratio)
            phase = "high" if ratio >= 1.30 else "deload" if ratio <= .80 else "normal"
            if name == "rpe-rolling":
                baseline = phase
            assert (row["phase"], row["base_phase"]) == (phase, baseline)
            expected = TRIPLES[phase]
            assert tuple(row[key] for key in FIELDS) == expected
            for key, actual, base in zip(FIELDS, expected, TRIPLES[baseline]):
                assert row["delta_" + key] == actual - base
            for field, ref in [("vs_previous", previous.get(name)), ("vs_base", baseline)]:
                if ref is None:
                    assert row[field] is None
                else:
                    diff = expected[0] - TRIPLES[ref][0]
                    assert row[field] == ("up" if diff > 0 else "down" if diff < 0 else "same")
            previous[name] = phase
    print("All 112 rows agree on loads, components, ratios, phases, targets, deltas and directions.")


def test_differences_are_not_consecutive_transitions_or_cancelled_totals():
    totals = {r["method"]: r for r in summarise(compare())}
    assert len(totals) == 4
    for name, counts, net, absolute in [
        ("rpe-rolling", (0, 0, 0, 1, 2, 3), (0, 0, 0), (0, 0, 0)),
        ("rpe-ewma", (2, 5, 7, 6, 7, 13), (-831, -62, -312), (1939, 186, 624)),
        ("trimp-rolling", (2, 2, 4, 1, 2, 3), (0, -62, 156), (1108, 62, 468)),
        ("trimp-ewma", (1, 7, 8, 5, 6, 11), (-1662, -124, -624), (2216, 186, 780)),
    ]:
        row = totals[name]
        assert (row["paired"], row["excluded"]) == (28, 0)
        assert tuple(row[f"vs_{ref}_{change}"] for ref in ("base", "previous")
                     for change in ("up", "down", "changed")) == counts
        assert tuple(row["net_" + key] for key in FIELDS) == net
        assert tuple(row["absolute_" + key] for key in FIELDS) == absolute


def test_missing_d11_removes_only_unsupported_comparisons():
    complete = list(compare())
    rows = list(compare(gap=True))
    for before, row in zip(complete, rows, strict=True):
        if row["method"].startswith("rpe") or row["day"] < 11:
            assert before == row
            continue
        if row["day"] == 11:
            assert row["load"] is None
        assert row["ratio"] is row["phase"] is row["vs_base"] is row["vs_previous"] is None
        assert all(row[k] is None and row["delta_" + k] is None for k in FIELDS)
    for result in summarise(rows):
        if result["method"].startswith("trimp"):
            assert (result["paired"], result["excluded"]) == (10, 18)
    missing = [row for row in rows if row["vs_base"] is None]
    assert len(missing) == 36
    for result in summarise(missing):
        assert result["paired"] == 0
        assert result["absolute_energy_kcal"] is result["net_protein_g"] is None
    assert direction(None, "high") is None
    print("D11 missing HR: 56 unchanged RPE rows, 20 paired TRIMP rows, 36 unavailable.")


@pytest.mark.parametrize("args,expected", [([], 4), (["--daily"], 112), (["--gap", "--daily"], 112)])
def test_cli_without_site_packages(args, expected):
    run = subprocess.run(
        [sys.executable, "-S", "-m", "scripts.compare_nutrition", *args],
        cwd=Path(__file__).resolve().parents[2], check=True, text=True, capture_output=True,
    )
    rows = list(csv.DictReader(run.stdout.splitlines()))
    assert len(rows) == expected
    if "--gap" in args:
        assert sum(row["energy_kcal"] == "" for row in rows) == 36
