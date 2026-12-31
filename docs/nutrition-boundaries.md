# Stage 4.2 · Load boundaries and effective dates

This is a precomputed test specification for the [Stage 4.1 rules](nutrition-rules.md)
at [7da3816](https://github.com/owdeky017-ui/training-adjusted-nutrition/tree/7da38160f1847a03baca546c3b72432b7414beb5).
Both experiments use synthetic records. No alternative nutrition driver or
additional athlete parameter is being evaluated.

## Part A · From training logs to targets

The [13 expected rows](nutrition-boundaries.csv) start from the same
78 kg, 178 cm, 22-year-old male profile with an activity factor of 1.55.
The resting estimate is 780 + 1112.5 − 110 + 5 = 1787.5 → 1788 kcal/day.
The activity-adjusted value is 1788 × 1.55 = 2771.4 → 2771 kcal/day.
Triples below are daily energy (kcal), protein (g) and carbohydrate (g).

| Result | Hand calculation | Expected triple |
| --- | --- | --- |
| Fixed, baseline or normal | 2771 × 1, 78 × 1.6, 78 × 5 | 2771, 125, 390 |
| Deload | 2771 × 0.90, 78 × 1.6, 78 × 3 | 2494, 125, 234 |
| High | 2771 × 1.10, 78 × 2, 78 × 6 | 3048, 156, 468 |

Start fresh for each row. Record the earlier load on 13 November 2026
and the recent load on 27 November. Use RPE 1 with duration in minutes
equal to the specified load. A zero means omit that session. The units are
chosen to make the arithmetic transparent. These are synthetic inputs.

1. On 27 November only the recent session is in the seven-day sum A.
   Both are in the 28-day total. Divide the total by four to obtain C.
   Round A and C independently to one decimal place.
2. A zero C gives an absent ratio (blank CSV field) and the baseline
   label. A zero A with positive C gives 0.00 and deload.
3. Otherwise round A / C to two decimals, then classify. Q ≤ 0.80 is
   deload, Q ≥ 1.30 is high and the intervening band is normal.
   The fixed triple stays constant. The last three CSV fields are dynamic.
4. Check the selected-day summary and the same date inside a later
   28-day series ending on 29 November. Check all six targets and the
   load label as well as the ratio. The selected day is also the last
   point of its own series.

### Cases that discriminate operation order

- Holding C at 100 makes 80, 81, 129 and 130 exact endpoint probes.
  200 is a separate high-load control.
- 0.804 → 0.80 and 1.296 → 1.30 change band if the raw quotient is
  classified first. 0.806 → 0.81 and 1.294 → 1.29 check their neighbours.
- For the acute probe the raw pair is (80.44, 99.90). For the chronic
  probe it is (80.40, 99.86). Either raw quotient exceeds 0.805.
  With the required component rounding both pairs become (80.4, 99.9).
  Their quotient is about 0.804805, which becomes 0.80. Skipping either
  component's rounding can therefore move a day into normal.

## Part B · Preserve the profile in force on each date

Use a separate account fixture and one 60-minute session at RPE 7 on
27 November 2026. On 27–29 November A = 420, C = 105, Q = 4.00.
Holding load constant isolates the effect of profile changes. No
earlier date has a baseline. Change only the weight, using a fresh
version from the previous successful save. The date comes from the
server. Simulate the day change in the API test without moving the system clock.

| State | Weight (kg) | Resting kcal | Fixed triple | High-load triple |
| --- | ---: | ---: | --- | --- |
| Initial, through 27 Nov | 78 | 1788 | 2771, 125, 390 | 3048, 156, 468 |
| 28 Nov, first save | 80 | 1808 | 2802, 128, 400 | 3082, 160, 480 |
| 28 Nov, correction | 82 | 1828 | 2833, 131, 410 | 3116, 164, 492 |
| 29 Nov, next save | 84 | 1848 | 2864, 134, 420 | 3150, 168, 504 |

For example, after the correction B = 820 + 1112.5 − 110 + 5 = 1827.5
→ 1828. T = 1828 × 1.55 = 2833.4 → 2833. High energy is
2833 × 1.10 = 3116.3 → 3116. Protein switches from 131 to 164 g and
carbohydrate from 410 to 492 g.

Check each save immediately. After the last edit the history must contain
exactly three effective weights, 78 → 82 → 84 kg. The intermediate 80 kg
must disappear. Reopen each date and check both its own summary and the
28 points ending 29 November. A current profile applied retroactively
would incorrectly change the earlier points. These are checks of software
behaviour, with no inference about individual nutritional adequacy.
