# Stage 1 verification guide

## Local demo

From the repository root, use Python 3.13 and Node 22.12 or later in the Node 22 line.
These PowerShell commands create a fresh environment. Skip the first command if it exists.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
.\.venv\Scripts\python.exe -m scripts.run_demo
```

Open [the React demo](http://127.0.0.1:8010/ui/) and use the temporary credentials
printed in the terminal. The demo binds to loopback. Each start creates a fresh
six-week sample in a temporary directory. Ctrl+C ends the demo and removes that
copy. Keep the terminal and credentials out of screenshots.

1. Choose **Heavy (Nov 21)**. Compare the protein intake with the fixed and dynamic targets.
2. Open [the Jinja view for the same date](http://127.0.0.1:8010/legacy?on_date=2026-11-21)
   in a second tab. Compare the three nutrient cards and warning.
3. Preview `100g chiken breast`. Cancel once, then confirm a corrected quantity.
   Check the intake change and remove the test row.
4. Sign out. Check that the other tab clears the previous account.

The React build includes Chart.js and works offline after setup. The original Jinja
page normally loads Chart.js from a CDN. Playwright supplies a local copy for comparison.

For saved work, follow [the existing database instructions](../README.md#run-the-web-prototype).
Back up each existing SQLite file and run `python -m alembic upgrade head` for the
selected environment. Revision `0004` adds a per-account import ID table. A downgrade
to `0003` discards that ID history and could allow a repeated import.
Build before starting or restarting FastAPI so it can mount `/ui/`. The root redirects to React after building. Keep `/legacy` for reference and backend-only fallback. New interface features belong in React.

For hot reload, run FastAPI on 127.0.0.1 port 8000 and `npm --prefix frontend run dev`
in another terminal. Open [Vite](http://127.0.0.1:5173/ui/). The proxy forwards
`/api` using the browser's original host. Both views use the same session and backend.

## API and page states

| Flow | Example | Expected behaviour |
| --- | --- | --- |
| Entry | `GET /api/context` | Show loading, retry on failure, then sign-in, setup or dashboard according to `account` and `profile_ready`. |
| Account | `POST /api/auth/register`, `/login`, `/setup`, `/logout` under `/api/auth` | Disable submission while saving. A changed account triggers a fresh context across tabs. |
| Profile | `GET /api/profile`, `PUT /api/profile` with the returned version | On 409 keep the draft, offer to reload saved values and show history. |
| Dashboard | `GET /api/summary?on_date=2026-11-21&days=28` | Display empty days, abort stale reads, flag incomplete totals and use the fixed target for each date. |
| Meal | `POST /api/food/preview` with `{"raw_text":"100g chiken breast"}` | Return the first 20 direct same-name or alias choices by ID or up to three typo suggestions. Cancelling leaves the log unchanged. |
| Save meal | `POST /api/food` with raw text, date as `on_date`, candidate `food_id` and `quantity_g` | Recheck the selection. Omit both selection fields for a unique match or send `unresolved: true` to keep the original text. Unconfirmed ambiguity gives 409. |
| Training | `POST /api/exercise` with `{"duration_min":30,"rpe":6,"on_date":"2026-11-21"}` | Show form validation, refresh totals on save and allow deletion. |

Use the session cookie and `X-Requested-With: XMLHttpRequest` on writes.
`X-Account-ID` guards against stale tabs. Ownership comes from the session.
A 401 on a signed-in page reloads the account. Check the origin and headers
on 403, then correct the input on 400 or 422.

### Interpreting food records

**Add Food** saves a unique name or alias in one action. It sends the original
description without a selected ID so the server keeps the automatic method
and the existing rule-based score. Scores from 0.62 to 0.95 combine name and
quantity rules. They have not been calibrated against observed correctness.
For example, “200g chicken breast” uses an alias in the demo catalogue, while
“200g chicken breast grilled” uses the canonical name. Both can identify the
same item. The difference in score alone cannot establish which meal was recorded more accurately.

Ambiguous names and close spellings require review. `confirmed` with null
confidence means a person chose a food and weight. A value of 1.0 would imply
unmeasured certainty. `unresolved` retains the input, with zero confidence
and missing nutrient values. The similarity cutoff only filters suggestions.
Historic manual entries cannot be converted back to automatic scores reliably.

## CSV

Use **Import or export CSV** in React. Provide UTF-8 text with these six columns.

```csv
import_id,date,type,food,duration_min,rpe
meal-1,2026-11-21,food,100g oats,,
training-1,2026-11-21,exercise,,30,6
```

Use a unique ID per account and row, ISO calendar dates, food amounts in the
description, minutes and RPE from 1 to 10. The API accepts 500 rows and up to
250,000 characters. Send `{"csv_text":"..."}` to `POST /api/logs/csv/preview`,
then to `POST /api/logs/csv` after review. Correct ambiguous names and invalid
rows before saving. CSV uses indexed names and aliases only. Unknown items, including close
spellings, are marked unresolved and shown before import. Saving revalidates the
entire file and commits import IDs and logs together. Deleting a log leaves its
import ID reserved. The 28-day download is a personal report of saved values,
including corrected weights. Its columns differ from the import template.

## Experiments

Use the activated Python environment from the project root. Write reports outside
the checkout. The following commands use temporary databases.

```powershell
python -m scripts.benchmark_summary ../summary.json
python -m scripts.evaluate_resolver ../resolver.json
python -m scripts.measure_catalogue ../inputs ../catalogue.json
```

The benchmark uses two synthetic owners and measures the full authenticated
summary for 7, 28 and 60 days. Each window has one initial request and 30 warm
requests. Add `--compare ../before.json` to assert that all three response
bodies still match a previous run. For the original baseline run the same
benchmark script against commit `2f666aa` in a separate checkout.

The resolver script separates three development cases from eight labelled
regression examples. Run that same script against `ce048ca` for the earlier
behaviour. Corrected scores assume a person selects the labelled candidate.
Compare prompt counts, incorrect automatic matches and the number of comparable
values behind each nutrient error. These small fixtures cannot estimate population accuracy.

### Catalogue inputs

Keep source data and generated files outside Git. For the optional catalogue
experiment prepare the following files under `../inputs`.

- Save the USDA FoodData Central [SR Legacy](https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip)
  and [Foundation](https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_foundation_food_csv_2025-04-24.zip)
  archives as `sr.zip` and `foundation.zip`.
- Extract `food.csv`, `branded_food.csv` and `food_nutrient.csv` from the
  [USDA branded archive](https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_branded_food_csv_2025-04-24.zip).
  Run [branded_extract.sql](../scripts/branded_extract.sql) in DuckDB from that
  directory to create `branded.csv`.
- Run [off_extract.sql](../scripts/off_extract.sql) with DuckDB and network access
  to create `off.csv` using [Open Food Facts contributors](https://huggingface.co/datasets/openfoodfacts/product-database)
  ([ODbL](https://opendatacommons.org/licenses/odbl/1-0/)). The live extract can
  change. Retain the input for repeat comparisons. Use `--off filename.csv` for a renamed extract.

The import uses per-100 g kcal and grams. It excludes kJ, missing fields and
implausible values and deduplicates by source and source ID. The experiment
compares two imports and existing logs. The sample combines US data with a
small Ireland/UK selection. It cannot represent the Irish market.
`scripts.import_catalogue` writes to the selected database if invoked directly.
Use `scripts.measure_catalogue` for the isolated experiment.

## PostgreSQL

Use a disposable local PostgreSQL 17 database with schema creation permission.
Set `FYP_REHEARSAL_URL` privately to a `postgresql+psycopg` URL on loopback.
Run `python -m scripts.rehearse_postgres ../comparison.json` and optionally
add `--directory ../inputs` to repeat the catalogue workload.

| Records | Ownership and checks |
| --- | --- |
| foods, food_aliases, exercises | Shared catalogue. Preserve source IDs, keys and candidate ordering. |
| users, login_sessions | Account and session state. Only synthetic accounts enter the rehearsal. |
| profiles, profile_history | Per owner. Compare current and historical measurements. |
| food_log, exercise_log, imported_rows | Per owner. Check counts, invalid owners, transactional rollback and API results. |

For a separate local API process with an existing PostgreSQL schema, set
`DATABASE_URL` privately and run `python -m uvicorn main:postgres_app --factory --host 127.0.0.1`.
The URL must point to loopback. Optional parameters are `sslmode` and
`connect_timeout`. This factory checks for an existing food table. It
performs no schema creation. A normal `main:app` launch still uses SQLite.
Keep the prototype on loopback. A deployment behind TLS termination would need
a trusted proxy configuration and a fresh verification of the origin checks.

The script finishes populating SQLite before taking a backup. It creates a new
schema from the same model metadata as the application, uses double precision for SQLite REAL values,
normalises UTC defaults and resets generated ID sequences. It tests API reads
and writes against SQLite, PostgreSQL and a restored SQLite file, then removes
the temporary schema. The SQLite Alembic chain stays in place. A live migration
would require a PostgreSQL migration history, a write freeze, verified backups
and a separately approved switch and recovery plan.

## Automated checks

Run the [pytest suite](../README.md#run-the-tests) and, from an activated
environment after the frontend build, run the browser checks.

```powershell
Set-Location frontend
npx playwright install chromium
npm test
```

The tests start a separate local service on port 8123. Set `BROWSER_CHANNEL=msedge`
to use installed Edge. Set `EVIDENCE_DIR` to an existing folder to capture
individual screenshots of synthetic accounts. [PR checks](../.github/workflows/checks.yml)
run the backend, migration, PostgreSQL and browser jobs on Linux.
