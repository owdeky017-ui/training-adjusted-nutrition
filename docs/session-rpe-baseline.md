# Stage 3.1 | Session-RPE reference cases

These are synthetic checks for FR-09, FR-12 and FR-13. They establish the
session-RPE part of E2 before heart-rate fields are added to the form.
The examples use the existing project convention. They test software
arithmetic and date selection, not physiological validity.

## Hand calculation

Take Monday 6 March 2028 as D. Count calendar dates, including D. The last
seven days start on 29 February (D−6). The last 28 start on 8 February
(D−27). Sum minutes × RPE over each interval, including every session on a
given day. Divide the 28-day total by four to express it per week, even when
the history is sparse. A missing day contributes zero recorded load.

| Date in 2028 | Type | Minutes × RPE | Load | Last 7 | Last 28 |
| --- | --- | ---: | ---: | ---: | ---: |
| 8 Feb | Cycling | 100 × 8 | 800 | — | 800 |
| 20 Feb | Running | 75 × 8 | 600 | — | 600 |
| 29 Feb | Strength | 30 × 6 | 180 | 180 | 180 |
| 6 Mar | Basketball | 45 × 8 | 360 | 360 | 360 |
| 6 Mar | Running | 15 × 4 | 60 | 60 | 60 |
| **Total** | | | **2,000** | **600** | **2,000** |

Chronic load is 2,000 / 4 = 500. The acute-to-chronic workload ratio (ACWR)
is 600 / 500 = 1.20. Moving just the strength session to 28 February removes
180 from the numerator, giving 420 / 500 = 0.84. Moving just the cycling
session to 7 February removes 800 from the 28-day sum, giving 600 / 300 = 2.00.

## Independent answers

Each row starts afresh. Changes refer to the five rows above unless stated
otherwise. The API tests use literal answers fixed before running the cases.
They compare each path directly against those answers.

| Case | Input | Acute | 28-day sum¹ | Chronic | ACWR | Phase |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| single | Only basketball, 6 Mar, 60 × 7 | 420 | 420 | 105 | 4.00 | high |
| same-day | Only the two 6 Mar sessions | 420 | 420 | 105 | 4.00 | high |
| leap-day | All five | 600 | 2,000 | 500 | 1.20 | normal |
| outside-seven | Move strength to 28 Feb | 420 | 2,000 | 500 | 0.84 | normal |
| outside-28 | Move cycling to 7 Feb | 600 | 1,200 | 300 | 2.00 | high |
| quiet-week | Only 8 and 20 Feb | 0 | 1,400 | 350 | 0.00 | deload |
| empty | No sessions in either window | 0 | 0 | 0 | null | baseline |
| decimal-rpe | 20 Feb 44 × 7.5, 29 Feb 30 × 6, 6 Mar 42 × 6 | 432 | 762 | 190.5 | 2.27 | high |
| fractional-minutes | 5 and 6 Mar, each 30.01 × 4 | 240.1 | 240.08 | 60 | 4.00 | high |

¹ Reference intermediate, before rounding. The API exposes the weekly
average. The last case uses API-only fractional minutes. Each log displays
120.0, but the window sums the original 120.04 twice. Round the acute sum
and weekly average separately to one decimal, then their ratio to two.
Check exact agreement at the returned precision. A zero denominator must
produce JSON null, not a numeric ratio. Keep that case out of numeric error
statistics. With a positive denominator and no recent training, zero is valid.

## Replay

From the repository root with the development dependencies installed, run

```console
python -m pytest -q -rP tests/api/test_session_rpe_baseline.py
```

The test fixture uses a temporary SQLite file. The API assigns the usual
18:00 placeholder. A separate timestamp check inserts rows directly to
test midnight, the last second of a day, another account, and a future
session. Only loads 80, 120, 160 and 240 belong to the owner's 28 days.
The last two give 400 / (600 / 4) = 2.67. The same D must retain that
ratio when it is the first point of a 7-, 28- or 60-day chart.

For a visual check use the [disposable demo](stage-one.md#local-demo).
Choose the dates above and save each session once. Reopen 6 March and
check the training load card. To move the strength entry, delete just that
entry on 29 February and add it on 28 February, then return to 6 March.
The card shows 1.2× and 0.84× respectively. The browser test exercises
these two states using the isolated Playwright server.

The API matrix checks the independent per-date queries, the batched
dashboard calculation and the last trend point. Its cases deliberately
overlap. They are regression examples, not a sample of athletes.
Heart-rate coverage and TRIMP evaluation remain outside Stage 3.1.
