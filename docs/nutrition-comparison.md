# Stage 3.5 · What changes if the training-load calculation changes?

The [baseline and comparison rules](nutrition-baseline.md) were frozen in
`ffc9c95` against PR #14 before implementing the
[offline experiment](../scripts/compare_nutrition.py). Only the load metric
and smoothing method vary. All methods use the same synthetic profile and
the existing nutrition function. The application still uses the original
rolling session-RPE baseline. No method is promoted.

## Reproduce

From the repository root with Python 3.13, print the summary and daily CSV
for complete readings, then repeat with just the D11 reading omitted.

```console
python -S -m scripts.compare_nutrition
python -S -m scripts.compare_nutrition --daily
python -S -m scripts.compare_nutrition --gap
python -S -m scripts.compare_nutrition --gap --daily
```

The CSV goes to stdout. No server, site packages or database are needed.
Each run returns four summary rows or four sets of 28 days. The daily
`load` is in the corresponding metric's units. Compare the resulting
bands and nutrient targets across metrics, never the raw load numbers.

## Complete data

| Metric and method | Days above / below baseline | Different days | Up / down from yesterday | Total switches |
| --- | ---: | ---: | ---: | ---: |
| session-RPE rolling | 0 / 0 | 0 | 1 / 2 | 3 |
| session-RPE EWMA | 2 / 5 | 7 | 6 / 7 | 13 |
| TRIMP rolling | 2 / 2 | 4 | 1 / 2 | 3 |
| TRIMP EWMA | 1 / 7 | 8 | 5 / 6 | 11 |

The reference is the dynamic target for that same day using rolling
session-RPE. `vs_base` compares the bands on a given day. `vs_previous`
compares consecutive days of one method, starting on D2. Each series has
28 paired days and 27 adjacent pairs. A day spent in a different band
does not necessarily represent a new switch.

| Metric and method | Energy kcal | Protein g | Carbohydrate g |
| --- | ---: | ---: | ---: |
| session-RPE rolling | 0 / 0 | 0 / 0 | 0 / 0 |
| session-RPE EWMA | −831 / 1939 | −62 / 186 | −312 / 624 |
| TRIMP rolling | 0 / 1108 | −62 / 62 | +156 / 468 |
| TRIMP EWMA | −1662 / 2216 | −124 / 186 | −624 / 780 |

Each cell gives the signed sum of daily differences followed by the sum
of their magnitudes. Units refer to targets across the cycle. No intake
was observed. On D11 and D12 the TRIMP rolling ratio is 1.28 against
1.34 for the baseline, reducing the simulated target by 277 kcal, 31 g
protein and 78 g carbohydrate each day. On D25 and D26 the ratios are
0.81 and 0.70 respectively. The daily difference is now +277 kcal,
0 g protein and +156 g carbohydrate. The energy changes cancel in the
signed sum but their magnitudes add to 1108 kcal.

## Missing readings and limits

With D11 missing, both session-RPE methods retain all 28 results.
The TRIMP methods each retain 10 paired days and exclude 18. D11 remains
inside the chronic rolling window through D28. EWMA restarts its warm-up.
Unavailable comparisons and targets are blank. They do not inherit fixed
targets or zeros. In the application the basketball session still adds
630 session-RPE and D11 remains high. An empty rolling session-RPE
baseline follows the existing fixed-target fallback.

One synthetic profile, one calendar and assigned heart rates cannot
establish physiological suitability or justify changing an individual's
targets. This measures sensitivity to software choices only.

## Verification

With development dependencies installed, run

```console
python -m pytest -q -rP tests/api/test_nutrition_baseline.py tests/unit/test_compare_nutrition.py
```

The [API tests](../tests/api/test_nutrition_baseline.py) use literal inputs
and expected values for both calendars. The [independent calculations](../tests/unit/test_compare_nutrition.py)
use direct sums, decimal heart-rate arithmetic, expanded exponential weights
and the hand-calculated target table. They check all complete combinations,
the gap, directional counts, signed and absolute differences, and the CLI.
No changes to the runtime API or schema are required.
