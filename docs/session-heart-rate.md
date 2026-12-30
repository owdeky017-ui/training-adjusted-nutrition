# Stage 3.2 · Heart rate at the time of recording

A profile correction can replace an earlier change on the same calendar day.
Replaying profile history would then give two sessions the same age. A session
can also have its own measured maximum or no measurement. Store the available
values and the origin of each value on the session. This repeats a few fields
but preserves the inputs the user saw. The five existing profile history
fields and the legacy profile heart-rate columns are unchanged.

## Record and read one session

For an account whose profile age on the selected date is 24, send this body to
`POST /api/exercise` with the usual authenticated session and request headers.

```json
{
  "on_date": "2026-11-28",
  "session_type": "running",
  "duration_min": 30,
  "rpe": 6,
  "heart_rate": {
    "average": {"bpm": 150, "source": "device_reading"},
    "resting": {"bpm": 55, "source": "manual"},
    "estimate_for_age": 24
  }
}
```

The response and the matching entry in `GET /api/summary` include the following
object for the example profile. The outer session source remains `manual`.

```json
{
  "heart_rate": {
    "average": {"bpm": 150, "source": "device_reading"},
    "resting": {"bpm": 55, "source": "manual"},
    "maximum": {"bpm": 191.2, "source": "tanaka_2001", "age": 24},
    "profile_sex": "female"
  }
}
```

- Omit `heart_rate` or any unavailable reading. Empty readings stay absent.
  The API omits the entire object when no information was recorded. An old
  average with no known origin has `source: null`.
- An empty `heart_rate` object or one with only null fields skips the profile
  history lookup. A reading or estimate requires a complete current profile
  and a valid profile for the training date. A missing or invalid profile
  returns 409 and no training row is added.
- Each entered value takes a numeric `bpm` from 1 to 300 in steps of 0.1.
  These are prototype input limits. The default source is `manual`.
  `device_reading` means the user copied a value from a device by hand.
  The application has no connection to a wearable.
- To enter a known maximum, send `"maximum": {"bpm": 195}` in place of
  `estimate_for_age`. Leaving both out never triggers an estimate.
- For available pairs the prototype requires resting < maximum,
  resting ≤ average and average ≤ maximum. An invalid pair, a forged origin
  or two competing maxima returns 422 before any session is written.
  Check the inputs or omit an uncertain maximum.

The collapsed panel shows **Included** when a number has been entered,
the browser reports invalid input or a source other than manual is selected.
Choosing **Copied from device** requires a value. An incomplete number or
missing device value opens the panel and focuses the field before any request.
Clear the inputs and select **Manual entry** to omit all readings.

## Opting into an estimate

The server uses the profile effective on the training date. The submitted
age confirms what was displayed. A mismatch returns 409 and saves nothing.
Refresh, check the selected date and profile, then choose the source again.

The existing helper rounds 208 − 0.7 × age to one decimal place. The project
limits this option to ages 18–81 to match the laboratory cohort described by
[Tanaka, Monahan and Seals (2001)](https://www.jacc.org/doi/full/10.1016/s0735-1097%2800%2901054-8).
This population estimate can differ from an individual's measured maximum.
The age restriction applies only to this option. It is a project choice.
The server records the method and input age with the result.

## Data path and upgrade

[HeartRate.jsx](../frontend/src/HeartRate.jsx) collects available readings.
[Entries.jsx](../frontend/src/Entries.jsx) submits them with the session.
[The route](../main.py) loads the account's dated profile and calls
[HeartRateInput.snapshot](../domain/heart_rate.py) within the write
transaction. The server copies the profile sex whenever it saves a reading.
This preserves the original context for subsequent analysis.
[The log serializer](../domain/exercises.py) reads those saved columns only.
The React log shows missing values and unknown sources separately.

[Revision 0008](../migrations/versions/0008_session_heart_rate.py) reuses
`exercise_log.hr_avg` and adds `hr_rest`, `hr_max`, `hr_avg_source`,
`hr_rest_source`, `hr_max_source`, `hr_max_age` and `hr_sex` as nullable columns.
There is no backfill from today's profile. Back up each existing SQLite
file and [upgrade it to head](../README.md#existing-files-and-first-setup).
Downgrading to 0007 drops all seven new columns and their contents.
It keeps the existing average. Rehearse downgrades on disposable copies only.

## Replay on a disposable account

1. Use the React dashboard with a 24-year-old profile. Enter the example.
   Reload and check 150, 55 and 191.2 bpm with their sources and a load of 180.
2. On the same profile edit date, change the age to 30. Record another
   session with an estimated maximum. Check that the first entry still
   shows age 24 and 191.2, while the second shows age 30 and 187.
3. Try average 145 with maximum 130. The draft stays editable and there is
   no new log. Clear maximum and save. Only the average should be present.
4. Run `python -m pytest -q tests/api/test_heart_rate.py tests/integration/test_migrations.py`.
   After a frontend build, run `npx playwright test -g heart-rate` in `frontend/`.

The dashboard still uses session-RPE for load and nutrition targets. This
change does not compute TRIMP, infer missing readings, add CSV columns or
change the legacy Jinja form. The CSV is insufficient to restore these inputs.
