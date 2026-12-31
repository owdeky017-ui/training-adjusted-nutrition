# Stage 4.1 · Daily nutrition rules

**Version.** This entire register, including every coefficient, unit, validation
limit, rounding point and example, describes the code at
[PR #15, b42e689](https://github.com/owdeky017-ui/training-adjusted-nutrition/tree/b42e689d2f9333d2d017ad36800f6766a2a693bd).
It records the existing software baseline on 31 December 2026. A profile edit
version is a concurrency token, separate from the rule version. Preserve
these [hand calculations](nutrition-hand-checks.csv) as a reference if a
later model changes.

## 1. Inputs and provenance

The [summary](../main.py) uses the five fields in
[ProfileValues](../domain/profiles.py) effective on the selected day.
The limits below are project input constraints. They do not establish the
physiological validity of the equation at those extremes. The examples
are synthetic software checks, not dietary advice.

| Input | Unit and accepted values | Source, scope and precision |
| --- | --- | --- |
| W, weight_kg | kg, 0 < W ≤ 700 | Profile. The React form offers steps of 0.1 kg. The API accepts finite floats. Use W directly in resting energy, protein and carbohydrate. |
| H, height_cm | cm, 0 < H ≤ 300 | Profile. The form offers steps of 0.1 cm. The API accepts finite floats. Use H directly in resting energy. |
| Y, age | years, integer 1–120 | Profile. Use the saved age directly. The original resting-energy study enrolled healthy adults aged 19–78. The wider software interval is outside that evidence in part. [Mifflin et al., 1990](https://doi.org/10.1093/ajcn/51.2.241) |
| Sex for the equation | male or female | Required profile category selecting the published offset. No rounding. The pure helper expects a validated profile and treats any non-male argument as the second branch. Never infer a missing category. |
| F, activity_factor | dimensionless, 1 ≤ F ≤ 3 | Habitual activity input. Project multiplier and presets. Use the stored finite value directly. No automatic adjustment from a particular workout. |
| M, duration_min | minutes, 0 < M ≤ 600 for new sessions | [ExerciseInput](../main.py) and [CSV input](../log_csv.py). Project bounds. Use the recorded value before any display rounding. |
| R, rpe | perceived effort on a 1–10 scale inclusive | User rating. Project bounds allow fractional values. The session-RPE method is described by [Foster et al., 2001](https://pubmed.ncbi.nlm.nih.gov/11708692/). |

[Profile.jsx](../frontend/src/Profile.jsx) offers 1.2 sedentary, 1.375
lightly active, 1.55 moderately active, 1.725 very active and 1.9 extremely
active. A saved custom value is retained. The [database default](../models.py)
of 1.375 and the [seed example](../data/seed.sql) of 1.55 are distinct.
The form requires an explicit selection on setup. The project does not
claim a measured mapping from these labels to expenditure.

Profile validation also rejects non-positive rounded targets in the
lowest band. The summary checks the current profile before calculating
targets. New profiles require all five fields. Do not treat the
validation ranges as instructions for selecting a user's inputs.

## 2. Calculation order

| Step | Expression, unit and scope | Provenance and rounding |
| --- | --- | --- |
| Resting estimate B | 10W + 6.25H − 5Y + S in kcal/day. S is +5 for male and −161 for female. Coefficients multiply kg, cm and years respectively. | Simplified equation for resting energy expenditure from [Mifflin et al., 1990](https://doi.org/10.1093/ajcn/51.2.241). The project calls the helper `bmr` and rounds the completed expression to an integer. It is an estimate. |
| Habitual energy T | B × F in kcal/day for both targets | Project implementation in [tdee](../domain/nutrition.py). Multiply the already rounded B, then round to an integer again. |
| Daily recorded load | Sum of M × R for the account on the calendar day, arbitrary session-RPE units | [daily_loads](../domain/load.py). Sum unrounded products. The one-decimal session display does not feed this sum. No logs mean zero recorded load. |
| Acute A | Sum of the last 7 calendar days, including today, in weekly load units | [rolling_windows](../domain/load.py). Project coupled 7/28 convention. Round the sum to one decimal. |
| Chronic C | Sum of the last 28 calendar days including today, divided by 4, in weekly load units | Round the weekly mean to one decimal. Both windows contain the current week. |
| Reported ratio Q | A ÷ C, dimensionless | [load_ratio](../domain/load.py). Divide the rounded components, then round to two decimals. A missing component or a zero denominator gives no ratio. Zero acute load with positive C gives 0. |
| Daily energy | T × energy multiplier, kcal/day | Use rounded T, then round the product to an integer. The project does not add logged exercise kcal separately. |
| Daily protein and carbohydrate | W × corresponding coefficient, g/day | Multiply the original weight independently by each g/kg/day coefficient, then round each result to an integer. The two outputs do not determine the energy target. |

Rounding is Python's [round](https://docs.python.org/3.13/library/functions.html#round)
at the stated step. Exactly halfway values select the even neighbour.
Binary floats can differ from exact decimal arithmetic. Do not round the
weight, individual load contributions or intermediate equation terms first.

## 3. Fixed and dynamic rules

The [summary's _day_snapshot](../main.py) calls [targets](../domain/nutrition.py)
twice. The fixed call always passes None, even on a high-load day. The
dynamic call passes the reported rolling session-RPE ratio. The band label
comes from the dynamic call's input. The table uses the same units for all rows.

| Case | Condition on Q | Energy × T | Protein g/kg/day | Carbohydrate g/kg/day |
| --- | --- | ---: | ---: | ---: |
| Fixed comparator | Ignored | 1.00 | 1.6 | 5 |
| Dynamic baseline | Unavailable | 1.00 | 1.6 | 5 |
| Dynamic deload | Q ≤ 0.80 | 0.90 | 1.6 | 3 |
| Dynamic normal | 0.80 < Q < 1.30 | 1.00 | 1.6 | 5 |
| Dynamic high | Q ≥ 1.30 | 1.10 | 2.0 | 6 |

- **Ratio bands.** [Gabbett, 2016](https://pmc.ncbi.nlm.nih.gov/articles/PMC4789704/)
  provides historical workload context for the approximate 0.8–1.3 region.
  The exact inequalities, daily labels and nutrient mapping are project
  decisions. They neither diagnose injury nor establish nutrient requirements.
- **Energy.** The 0.90, 1.00 and 1.10 multipliers are prototype assumptions.
  Habitual activity can already reflect training. The additional adjustment
  has no individual calibration. Its 10% is distinct from the separate
  intake tolerance used downstream.
- **Protein.** [Jäger et al., 2017, position 2](https://doi.org/10.1186/s12970-017-0177-8)
  discusses 1.4–2.0 g/kg/day for most exercising individuals. Selecting
  1.6 and 2.0 and switching by workload ratio are project decisions.
- **Carbohydrate.** [Thomas, Erdman and Burke, 2016, Table 2](https://doi.org/10.1249/MSS.0000000000000852)
  describes training contexts with ranges of 3–5, 5–7 and 6–10 g/kg/day.
  The project selects 3, 5 and 6. The published contexts and the application's
  ratio bands are different classifications. The mapping is a hypothesis.

The stored goal type and per-profile protein coefficient, sport label,
heart-rate score and EWMA do not select targets in this version. The
[Stage 3.5 comparison](nutrition-comparison.md) remains offline.
The form's activity presets and the input ranges are software choices.

## 4. Independent hand examples

The [CSV](nutrition-hand-checks.csv) contains literal inputs and hand-derived
answers. Q is supplied directly. Values in parentheses below are daily
kcal, protein g and carbohydrate g. These examples check arithmetic only.

- **A, normal.** 74.2 kg, 176 cm, 31 years, male. B = 742 + 1100 − 155
  + 5 = 1692. T = 1692 × 1.55 = 2622.6 → 2623. Protein is 118.72 → 119.
  Carbohydrate is 371. At Q = 1.20 both outputs are (2623, 119, 371).
- **B, deload.** 63.5 kg, 166 cm, 31 years, female. B = 635 + 1037.5
  − 155 − 161 = 1356.5 → 1356. T = 1356 × 1.375 = 1864.5 → 1864.
  Fixed (1864, 102, 318) follows from 101.6 and 317.5 g.
  At Q = 0.60 energy is 1677.6 → 1678 and carbohydrate is
  190.5 → 190. Dynamic (1678, 102, 190).
- **C, high.** 75 kg, 172 cm, 26 years, male. B = 750 + 1075 − 130
  + 5 = 1700. T = 1700 × 1.4 = 2380. The custom activity factor is an
  accepted model input. Fixed (2380, 120, 375). At Q = 1.40,
  2380 × 1.10 = 2618 and 75 × 2 and 75 × 6 give 150 and 450.
  Dynamic (2618, 150, 450).
- **D, rounding order.** Use B's profile and Q = 1.50. Fixed
  (1864, 102, 318). Dynamic (2050, 127, 381) follows from
  1864 × 1.10 = 2050.4. Skipping the integer rounding of T would give
  1864.5 × 1.10 = 2050.95 → 2051. This one-kcal difference is a
  regression check on calculation order.

The four cases leave the full threshold and date-history matrix for
Stage 4.2. No change to calculation policy or existing experiments is
part of this register.
