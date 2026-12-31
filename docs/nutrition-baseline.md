# Stage 3.5 · Freeze the nutrition baseline

Reference revision: PR #14, `ea06596`. This is a software regression check
using a synthetic test profile. The numbers describe the existing application.
They are not individual dietary guidance or an injury assessment.

## Decision before comparison

Keep the deployed calculation path unchanged. The live summary computes
two targets. The fixed target ignores the load ratio. The dynamic baseline
uses **session-RPE with coupled rolling 7/28 windows**. Retain the same
profile, rounding and cutoffs for every offline comparison. None of the
other methods is selected for use. A single synthetic calendar cannot
justify replacing the baseline. Any later adoption needs a separate
decision with rationale, thresholds and regression evidence.

## Independent arithmetic

Use the existing test fixture from data/seed.sql. The input is 78 kg,
178 cm, age 22, male, activity factor 1.55. Apply the existing integer
rounding at each defined step (ties to even).

- Resting value = 780 + 1112.5 − 110 + 5 = 1787.5 → 1788.
- Fixed energy = 1788 × 1.55 = 2771.4 → 2771.
- Base protein = 78 × 1.6 = 124.8 → 125. Base carbohydrate = 78 × 5 = 390.
- High energy = 2771 × 1.10 → 3048. Protein = 78 × 2 = 156.
  Carbohydrate = 78 × 6 = 468.
- Deload energy = 2771 × 0.90 → 2494. Protein stays at 125.
  Carbohydrate = 78 × 3 = 234.

| Reported ratio | Band | kcal | Protein g | Carbohydrate g |
| --- | --- | ---: | ---: | ---: |
| No denominator | baseline | 2771 | 125 | 390 |
| ≤ 0.80 | deload | 2494 | 125 | 234 |
| Above 0.80 and below 1.30 | normal | 2771 | 125 | 390 |
| ≥ 1.30 | high | 3048 | 156 | 468 |

Use the [frozen E6 cycle](e6-protocol.md) with its 84 warm-up days.
D1 is 2028-03-06 and D28 is 2028-04-02. D11 has a rolling total of
1995 and a weekly mean of 5955 / 4 = 1488.75 → 1488.8. The ratio is
1.34, so the baseline is high. D25 gives 1185 / 1702.5 → 0.70, deload.
The prior E6 rolling ratios predict normal D1–10, high D11–19, normal
D20–24, deload D25–28. That is 15 normal, 9 high and 4 deload days.
A day with zero sessions is still part of the window.

The API regression fixture uses literal session inputs, ratios, bands
and target triples without importing the experiment or target functions.
It checks both the trend and selected-day response. Record the results
before building the offline alternatives.

## Comparison rules

Keep the same durations and RPE. The four training days of each week
use average heart rates of 120, 135, 150 and 165 bpm in chronological
order, resting 60 and maximum 180, with the original profile sex.
These are added synthetic observations for this stage. E6 had no
measured heart-rate dataset. Rest days carry zero. The primary run uses
complete inputs. A separate run removes only the D11 readings.

Compare session-RPE and TRIMP, each with rolling and EWMA 7/28. Use
Stage 3.3 scoring and Stage 3.4 initialization and reporting precision.
For each day report candidate minus rolling session-RPE for energy,
protein and carbohydrate. Count higher and lower bands relative to the
same day's baseline. Also count within-method transitions from D2 to D28,
including direction. Never bridge unavailable dates. Exclude missing
candidate ratios from paired comparisons and report the excluded count.
An incomplete TRIMP window has no experimental target or delta. The
production session-RPE target remains available. Report signed totals
and sums of absolute daily differences separately to expose cancellation.
These describe model outputs only.
