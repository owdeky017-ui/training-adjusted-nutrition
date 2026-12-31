# Stage 3.3 · Session scores and coverage

[Hand calculations](trimp-reference.md) define nine numeric references and
two window examples. This stage uses the existing Banister coefficient sets
and the heart-rate snapshot from Stage 3.2.

## From the form to storage

1. The React form still requires minutes and RPE. Heart rates are optional.
   An age-based maximum must be requested explicitly. The route checks
   the profile and uses the sex effective on the training date.
2. [The calculator](../domain/load.py) requires a positive duration, a
   positive reserve, average between resting and maximum inclusive and a
   known coefficient set. Missing sex gives no score. An unknown code raises
   `ValueError` in the pure calculator. Legacy invalid data yields an
   unavailable score and a reason when reading the log.
3. [POST /api/exercise](../main.py) accepts no client-calculated score.
   The server writes the one-decimal score to the existing nullable
   `exercise_log.trimp` column in the session transaction. An incomplete
   submission can still save the training with a null score. Contradictory
   heart rates fail validation. Profile conflicts still return 409.
4. Reads use the original duration, heart rates and sex on each row.
   Recomputing from these inputs supports complete Stage 3.2 records with
   no stored score. It also excludes historical numbers without sufficient
   inputs. Reads leave the database untouched. A later profile correction
   cannot change the inputs. A future formula change would need a versioning
   decision before results could be compared across versions.

## Response and window rules

POST and the exercise entries in GET /api/summary return `trimp` (AU or
null) and `trimp_reason` (text or null). The existing `today.load`, trend
`ratio` and nutrition fields continue to use session-RPE. Both `today.trimp`
and each `series[i].trimp` use the following shape. This example includes
a game without readings alongside a scored session.

```json
{
  "daily": null, "acute": null, "chronic": null,
  "ratio": null, "phase": "incomplete",
  "coverage": {
    "day": {"covered": 1, "total": 2},
    "7d": {"covered": 2, "total": 3},
    "28d": {"covered": 3, "total": 4}
  }
}
```

| Observations in a period | Score | Coverage |
| --- | --- | --- |
| No sessions logged | 0 | 0 / 0 |
| One valid score of zero | 0 | 1 / 1 |
| A session missing any required input | null | 0 / 1 |
| Two valid sessions and one missing score | null | 2 / 3 |

Counts refer to logged sessions. No entries cannot prove that a person
rested. Each window is checked independently. An unscored session 7–27
days before the selected date leaves the acute value available but the
chronic value and ratio unavailable. A complete window with a zero
denominator has phase `baseline` and no ratio. Otherwise the display bands
follow the existing ACWR thresholds. TRIMP is a comparison view only.

The summary requests the user's rows for the visible dates plus 27 earlier
days in a single bounded query. It projects only the fields needed for both
load measures. Session-RPE uses unrounded products. TRIMP sums rounded
session scores in integer tenths. Round the 28-day weekly mean to one
decimal, then the ratio to two, as in Stage 3.1. Rounding the denominator
can produce a value just above 4 when all training falls in the recent week.

[LoadView.jsx](../frontend/src/LoadView.jsx) switches both windows, phase,
ratio and Chart.js legend locally. Missing ratio points leave gaps. The
session log explains missing inputs. CSV imports lacking readings reduce
coverage. The legacy Jinja dashboard remains on session-RPE.

## Verify with disposable data

From the repository root in the project virtual environment run
`python -m pytest -q -rP tests/unit/test_trimp_reference.py tests/api/test_trimp.py`.
After building the React app, run `npx playwright test -g TRIMP` in
`frontend/`. To capture the browser examples set `REVIEW_EVIDENCE_DIR` to
a fresh local directory. The desktop example changes the metric, checks
the nutrient cards, adds an unmeasured game and deletes it. The mobile
example compares an empty day, a scored zero and a missing reading.
