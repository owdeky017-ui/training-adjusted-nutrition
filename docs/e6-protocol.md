# E6 protocol · Stage 3.4

Frozen before implementation on 31 December 2026. This is a deterministic
software experiment with synthetic basketball sessions. Its question is how
quickly each ratio signals two planned schedule changes and how often the
same rule signals elsewhere. No personal data, clinical outcome or change
to the dashboard or nutrient calculation is involved.

## One calendar, two methods

Use a daily session-RPE sequence in chronological order. Within each day sum
minutes × RPE across all sessions without intermediate rounding. A base week
has 60 × 5, 40 × 6, rest, 60 × 6, rest, 60 × 7, rest. These are designed
loads, not exercise advice. Scale minutes only. Start D1 on the first day
of a week. Prepend 12 base weeks (84 days, D−83 to D0) to both methods.
Consume the entire history. Score only the last 28 days.

| Days | Multiplier | Daily loads in order | Label |
| --- | ---: | --- | --- |
| 1–7 | 1 | 300, 240, 0, 360, 0, 420, 0 | Steady |
| 8–14 | 1.75 | 525, 420, 0, 630, 0, 735, 0 | Increase on D8 |
| 15–21 | 1.75 | 525, 420, 0, 630, 0, 735, 0 | Hold |
| 22–28 | 0.5 | 150, 120, 0, 180, 0, 210, 0 | Decrease on D22 |

- **Rolling** includes today. Acute is the last seven daily loads summed.
  Chronic is the last 28 summed and divided by four. Require every day in
  each window independently. Follow the Stage 3.1 rounding convention.
- **EWMA** uses two daily states. Seed both from the first known load.
  For each following day update each state with
  `m = alpha * x + (1 - alpha) * m`, where `alpha = 2 / (span + 1)`.
  Use spans 7 and 28. Multiply each state by seven for weekly units.
  Never feed rounded values back. Require three chronic spans of consecutive
  known days, including the seed, before publishing a result. After 83
  updates the chronic seed weight is (27/29)^83, about 0.27%. Do not
  restart on D1. For sensitivity rerun with acute spans 5 and 10 only.
  [Equations 1 and 2 in the methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC9603164/)
  give the recurrence and decay. Seeding, the reporting delay, rounding,
  schedule and detector here are explicit project choices.
- **Missingness** is an input decision. In this experiment a zero is a
  scheduled rest day. An explicit unknown day is None and invalidates
  rolling windows containing it. Restart both EWMA states after a gap and
  repeat the warm-up. Never omit dates or impute unknowns. No gaps are
  planted in the scored calendar. Exercise the gap rule separately.
  Empty application log dates still denote zero recorded load and prove
  nothing about real rest.
- Report weekly components to one decimal, then divide acute by chronic
  and round to two decimals using Python round. Missing components and a
  zero denominator produce no ratio. Both approaches include today's load
  in both components. The same constant 100 every day gives 700/700 = 1.
  After 84 days at 100, a day at 200 gives rolling 800/725 = 1.10.
  EWMA gives 7 × 125 and 7 × (100 + 200/29), so 875/748.3 = 1.17.

## Detection rule fixed before inspecting results

Use the project's display cutoffs on the reported ratios. An up signal
is entry into ratio ≥ 1.30 and a down signal is entry into ratio ≤ 0.80.
Compare to the previous day, including D0 for D1. Require both ratios.
Remaining in a band produces no further signals. A return to neutral
produces none. A direct jump to the opposite band counts as an entry.

Match the first up entry on D8–D14 to D8 and the first down entry on
D22–D28 to D22. Delay is signal day minus change day, so same day is
zero. Report a miss if no such signal exists. All other entries, including
duplicates and wrong directions, are false alerts. Report their dates,
direction and count per 28 days. Keep daily load, both components, ratio,
signal and match for every method. A missed change has no numeric delay.
No selection of a winner or retuning from this one synthetic cycle.
