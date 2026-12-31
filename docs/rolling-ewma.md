# Rolling ACWR and EWMA · Stage 3.4

The [E6 protocol](e6-protocol.md) was committed first at `555f06d`. It fixes the
112 input days, rounding, event windows and treatment of unknowns. The
question is how smoothing changes the time to signal a planned increase or
decrease in a simulated basketball schedule. The metric stays session-RPE.

## Reproduce from the repository root

```console
python -S -m scripts.compare_load
python -S -m scripts.compare_load --daily
```

The first command prints four CSV rows. The second prints all 112 scored
rows (four methods × 28 days) with the previous ratio, signal and match.
Redirect stdout to a new file to keep either result. Both commands work
without installed site packages or a database. To check the results in the
project environment run

```console
python -m pytest -q -rP tests/unit/test_load_smoothing.py tests/unit/test_compare_load.py tests/integration/test_daily_loads.py
```

## Results on this calendar

| Method (days) | Up entry / delay | Down entry / delay | Misses out of 2 | False entries in 28 days |
| --- | --- | --- | ---: | --- |
| Rolling 7/28 | D11 / 3 days | D25 / 3 days | 0 | 0 |
| EWMA 7/28 | D9 / 1 day | D24 / 2 days | 0 | 5 up on D11, 13, 15, 18, 20 |
| EWMA 5/28 | D8 / 0 days | D23 / 1 day | 0 | 7 total, down on D3 and 5 plus the same five up entries |
| EWMA 10/28 | D13 / 5 days | D26 / 4 days | 0 | 0 |

In the primary comparison the 7/28 EWMA ratio moved from 1.24 on D8 to 1.34 on D9.
The increase was detected one day after the scheduled change. D10
was a rest day. The ratio fell to 1.08 and rose to 1.38 on D11.
D11 counted as a duplicate because D9 had already matched the only
planned increase. Rolling first entered the high band on D11 at 1.34.

The primary EWMA detected the two changes two days and one day earlier
respectively. It also signalled five extra entries. Shortening the acute
span made the detector more sensitive to alternating play and rest.
Lengthening it delayed both detections. These counts depend on the
synthetic schedule, thresholds and matching rule. They are descriptive,
with only one change in each direction and no real participant outcomes.

## Implementation and checks

- [Daily loads and windows](../domain/load.py) — `daily_loads` is the single
  bounded read. It builds an ordered, complete calendar for the account.
  The two pure functions accept one non-negative number or None per day.
  Both return a pair per input day. Its `.ratio` uses the existing rounding.
  The summary still uses the rolling method, with 27 days before its first
  visible date. It preserves the separate Stage 3.3 TRIMP coverage rules.
- [Offline comparison](../scripts/compare_load.py) — supply all warm-up
  days before slicing outputs. The EWMA seed still carries a weight of
  (27/29)^28 after 28 updates. A later individual observation carries
  only (2/29) × (27/29)^28 after 28 more days. A 28-day SQL slice would
  discard earlier information. No EWMA query or switch was added to the API.
- [Independent arithmetic](../tests/unit/test_compare_load.py) — for each
  component, expand the seed and daily weights as rational numbers,
  convert only for final rounding and compare with the recursive result.
  The tests cover all 112 rows, D0, missed events, duplicates and the
  sensitivity runs. [Gap tests](../tests/unit/test_load_smoothing.py)
  separate rest from unknowns and move a single impulse beyond 28 days.
- [Database check](../tests/integration/test_daily_loads.py) — read a
  synthetic 112-day interval including leap day and same-day sessions.
  Verify account boundaries, one query, no extra queries during smoothing
  and preservation of missing heart-rate coverage.

There is no change to the nutrition calculation, database schema or UI.
The comparison does not establish a preferred model for other schedules.
