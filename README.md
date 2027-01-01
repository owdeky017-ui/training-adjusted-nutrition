# Training-Load-Driven Nutrient Requirements and Intake Deviation

Nutrition targets that move with training load.

[Try the disposable React demo](docs/stage-one.md#local-demo) · [Review the Stage 1 experiments](docs/stage-one.md#experiments)

## Structure

- `domain/` — core calculation modules (`resolver.py`, `load.py`, `nutrition.py`, `deviation.py`)
- `data/` — frozen pre-Alembic snapshot (`schema.sql`) and minimal test seed (`seed.sql`)
- `scripts/` — database init (`init_db.py`), 6-week demo seed (`seed_demo.py`), and USDA API importer (`import_foods.py`)
- `templates/` — Jinja reference pages at `/legacy`, with a fallback at `/` before the first build
- `frontend/` — React and Vite application at `/ui/`, the default entry after building
- `scripts/run_demo.py` — disposable local demo with a temporary account
- `scripts/import_exercises.py` — verified Free Exercise DB text import and offline snapshot
- `scripts/import_catalogue.py` — checked USDA archive and Open Food Facts import
- [E1.1 independent food annotation guide](docs/e1-annotation.md) — evidence rules, coverage plan and blank worksheet
- [E1.2 frozen food answers](docs/e1-answers/) — 400 authored inputs, source evidence and independent checks
- [E1.3 grouped holdout](docs/e1-holdout/) — partition rules, frozen membership and leakage checks
- [USDA portion references and short names](docs/usda-portions.md) — isolated replay, explicit selection and provenance
- `scripts/benchmark_summary.py`, `evaluate_resolver.py`, `measure_catalogue.py` and `rehearse_postgres.py` — isolated experiments
- `static/` — styles shared by both interfaces
- `log_csv.py` — account-specific CSV preview, import and report export
- `tests/` — pytest unit, integration and API tests
- `migrations/` — Alembic revisions, configuration and SQLite compatibility helpers
- `database.py` — SQLite connections and safe database creation
- `auth.py` — registration, sign-in, session lookup, sign-out and initial profile setup
- `domain/profiles.py` — shared profile validation, daily versions and date lookup
- `domain/exercises.py` — shared exercise search, catalogue details and session responses
- `main.py` — FastAPI server and REST JSON endpoints

## SQLAlchemy in this project

`models.py` maps the seven original tables in `data/schema.sql`, the
session table `login_sessions` from revision `0002`, `profile_history` from
`0003` and `imported_rows` from `0004`. Revision `0005` adds `portion_source` to
`food_log`. Revision `0006` adds session type and source to `exercise_log`.
Revision `0007` adds nullable distance and reported workout energy to the same table.
Revision `0008` adds seven nullable fields for heart-rate inputs and their origins.
Revision `0009` adds `food_portions` and an optional reference snapshot on `food_log`.
The migration neither imports USDA data nor assigns weights to historical meals.
Use `python -m scripts.check_portions <extract-directory>` to verify local extracts
without changing either application database.
Back up existing files and upgrade each to head before launching.
If a summary or food write fails with `no such column: portion_reference`,
check `python -m alembic current` in the selected `FYP_DB_ENV`. Development
and demo have separate migration histories. At revision 0009 an empty
`food_portions` table is valid. Existing food-specific serving labels still work.
Opening the app requires an existing database. Importing the models never creates tables or migrates data.
Setup applies Alembic revisions to a private file before seeding it. SQLite
remains the local database. [The PostgreSQL rehearsal](docs/stage-one.md#postgresql)
compares synthetic copies in a separate schema.

FastAPI resolves `account: CurrentAccount` before calling a protected route.
The dependency looks up the session and returns the signed-in account or raises
HTTP 401. For example, a food log query inside a protected route can use the
account ID directly.

```python
from sqlalchemy import select
from auth import CurrentAccount
from database import SessionLocal
from models import FoodLog

def food_log_ids(account: CurrentAccount):
    with SessionLocal() as session:
        query = select(FoodLog.id).where(FoodLog.user_id == account.id).order_by(FoodLog.id)
        return session.scalars(query).all()
```

The engine uses the existing file checks and foreign-key settings. NullPool closes the
connection when a session releases it, keeping demo and temporary files separate.

For writes, the route uses `with SessionLocal.begin() as session`. A helper such as
`log_food` adds a record to that session. A flush sends pending SQL to the database
and can supply a generated ID. The enclosing transaction commits on success and
rolls back on error. See `tests/integration/test_orm.py` for a failed second write.

## Training load in this prototype

The dashboard records duration and perceived effort (RPE) for a whole session.
The load functions default to `session_rpe` because those are the inputs the
web form captures. A 60-minute session at RPE 7 contributes 420 units. The
seven-day sum is the acute load. The 28-day sum divided by four gives the
weekly chronic load.

Select TRIMP on the React dashboard to compare a second load measure from
session heart rates. A window with any unscored training returns no TRIMP
total. The coverage counts distinguish missing readings from an empty day
and a measured zero. Nutrition calculations continue to use session-RPE.

### Stage 2.1 · Link one exercise to a session

Build the [React dashboard](#react-dashboard) and run the [disposable demo](docs/stage-one.md#local-demo).
Open `/ui/`, choose a day and select **Browse exercises**. Search for
`barbell squat`, pick **Barbell Squat**, enter 30 minutes at RPE 6 and save.
Reload the page and check **Training Log** for the selected day. The new
session adds 180 units. Deleting its row leaves the shared exercise available.
The exercise is optional for every session type.

- `GET /api/exercises?q=barbell` requires a signed-in account. It searches
  names, equipment and primary muscles. Each of the first five words must
  occur in at least one of these fields, in any order. For example, try
  `barbell glutes` or `bench barbell`. A blank query browses the catalogue.
  Results are limited to 20 items ordered by name and ID. The disposable demo
  includes ten examples from `scripts/seed_demo.py` plus the optional text catalogue below.
- `POST /api/exercise` accepts an optional `exercise_id` from that list.
  For example, with demo ID 1, send
  `{"on_date":"2026-12-17","duration_min":30,"rpe":6,"exercise_id":1}`.
  The server resolves the account from the session and rejects an unknown
  exercise with HTTP 422. It assigns 18:00 as the existing placeholder time.
- `GET /api/summary?on_date=2026-12-17` includes catalogue details under
  `exercise` for linked rows. Unlinked rows omit the exercise details.
  `DELETE /api/exercise/{log_id}` takes the owner's **log ID**.

Both seed scripts validate non-null `primary_muscles` values as JSON arrays
of strings before publishing the database. Future imports must do the same.
The link uses the existing nullable foreign key. MET is descriptive
and may be unavailable. Load still counts duration × RPE once per session.
The legacy form and CSV format continue to support general sessions.

### Stage 2.2 · Record a whole training session

Choose a session type in the React form (general, strength, running, cycling,
basketball or other). Minutes and perceived effort apply to the entire session.
The React and legacy forms accept whole minutes from 5 to 600. The API and CSV
import still accept positive durations up to 600 minutes. A 24-minute run at
RPE 6 adds 144 units, regardless of distance.

An optional exercise describes that session. Adding its reference contributes
no extra load. For example, basketball for 60 minutes at RPE 7 and strength
for 30 minutes at RPE 6 add 420 + 180 units on the selected day.

`POST /api/exercise` accepts `session_type` and defaults to `general` for older
clients. The server assigns the source. API and web entries are `manual`,
six-column CSV imports are general sessions with source `csv`, and newly seeded
sample entries use `demo`. CSV reports include both fields. Revision `0006`
preserves historical rows with unknown type and source. The UI displays the
recorded calendar date and labels missing metadata explicitly.

### Stage 2.3 · Optional activity details

The React form and `POST /api/exercise` accept the following optional fields.
These input limits apply to the prototype.

| Session type | Field | Range | Step |
| --- | --- | --- | --- |
| Strength | `sets` | 1–100 | 1 |
| Strength | `reps` per set | 1–1,000 | 1 |
| Strength | `weight_kg` of external resistance | 0–2,000 kg | 0.01 kg |
| Running or cycling | `distance_km` | 0.001–1,000 km | 0.001 km |
| Any | `workout_kcal` reported by the user | 0–20,000 kcal | 1 kcal |

For one exercise with equal sets, the server calculates `volume_load` when all
three strength fields are present. Four sets of eight reps at 80 kg give
2,560 kg of external volume. Leaving weight blank preserves the available
details. An explicit zero records zero external weight.

A 30-minute session at RPE 6 contributes 180 units to the load windows.
Reported workout energy is a separate value. Only food contributes to recorded
intake. Volume, distance and reported energy have no effect on nutrition targets.
Only available details appear in the session response. The CSV report includes
all six detail columns and appends the linked exercise name in `exercise`.
Food rows and sessions without a link leave that cell empty. The six-column
import format still accepts general sessions.

### Stage 2.3.1 · Add the Free Exercise DB text catalogue

From the repository root, activate the virtual environment and use an
[existing, migrated database](#existing-files-and-first-setup). The first
command downloads the pinned JSON and imports it. The second runs offline.

```console
python -m scripts.import_exercises --download
python -m scripts.import_exercises
```

The selected database is `data/fyp.db` by default or `data/demo.db` with
`FYP_DB_ENV=demo`. Run the offline command separately for each database you
want to populate. The disposable demo reads the cleaned local snapshot on
startup when available. It still works with its ten examples when absent.
No network call is made during startup or search.

[Free Exercise DB at a304abf](https://github.com/yuhonas/free-exercise-db/blob/a304abf2afcf2d2e89db658431f2a1ae52b5ebf1/README.md#license--attribution)
publishes the JSON data under The Unlicense and flags image rights separately.
The importer verifies the file digest and saves only the allowed text fields in
`data/free-exercise-db-a304abf.json`, excluded from Git. It never fetches images
or stores image references. The 897 records include name, category, level,
equipment, mechanics, force, primary and secondary muscles and ordered instructions.
Blank steps are removed. Iron Cross and Side Jackknife have no steps in this
snapshot. Missing instructions and MET values stay null.

Each upstream ID gets a `free-exercise-db:` prefix. A single transaction adds
only new IDs. Repeating the import skips existing IDs, preserving edits and
log references. Equal names from different sources keep separate IDs. For
example, search for `barbell squat` to compare the original example with the
labelled Free Exercise DB entry. Try `dumbbell chest` and save **Dumbbell
Bench Press**. Search and linked log responses include `catalogue` for these
imports. The session's own `source` still describes how the user recorded it.
The existing picker suggests narrowing the search when it shows 20 results.

### Stage 2.3.2 · Browse the exercise library

After building the React app, sign in and open **Exercise library** at
`/ui/#exercises` or **Open full library** in the training form. The original
quick picker remains available. The library uses three authenticated reads.

- `GET /api/exercises/filters` lists primary muscles, equipment and levels found locally.
- `GET /api/exercises/library?q=bench&muscle=chest&equipment=dumbbell&level=beginner&page=1`
  combines text search with exact filters and returns up to 12 items, total count,
  page and page size. Results are ordered by name and ID.
- `GET /api/exercises/{exercise_id}` returns one exercise and its ordered steps.
  Desktop previews the first result. On a phone, tap a row to open the details.

The library and quick picker use the first five whitespace-separated words.
The search box retains the text as typed. Changes to spacing or words after
the fifth keep the current page and selection without repeating a request.

With the optional catalogue, try **Dumbbell Bench Press**. **Add to training**
returns one exercise to the current session draft. Only **Add Session** saves
the log and contributes load. Switching between the dashboard and the library
keeps unsaved entries in the mounted form. Reloading discards unsaved edits.

Missing metadata and instructions are labelled. The page shows a static
placeholder for demonstrations. See the [media rights review](docs/exercise-media.md)
for candidate sources and the proposed review process.

### Stage 3.1 · Verify session-RPE and ACWR

The [worked examples and replay steps](docs/session-rpe-baseline.md) cover
the 7- and 28-day calendar windows, the difference between zero and missing
ACWR, and rounding. Run `python -m pytest -q -rP tests/api/test_session_rpe_baseline.py`
to compare the per-date queries and dashboard against fixed answers.
The browser suite also moves a session across the leap-day boundary.

### Stage 3.2 · Save heart rate with the training session

Open **Heart rate** in the React session form. Enter any available readings
and choose their sources. Leave maximum blank to skip it or explicitly select
**Estimate from age**. The session keeps the original readings and estimate
after a profile change. Device values are transcribed by hand. Load still uses
minutes × RPE. The CSV format is unchanged.

See [the request, storage decisions and replay steps](docs/session-heart-rate.md).
[Back up and upgrade each existing SQLite file](#existing-files-and-first-setup)
before starting this version.

### Stage 3.3 · Compare TRIMP and session-RPE

Log minutes and RPE and, when available, average, resting and maximum heart
rate. The server stores the score with the training session. The metric
switch changes the load card and ratio trend together. The coverage panel
shows how many sessions can be scored on the selected day and in the two
windows. A missing reading never becomes a zero contribution.

See the [independent calculations](docs/trimp-reference.md) and
[API, historical data policy and verification steps](docs/trimp.md).
This stage reuses schema 0008. No backfill or new migration is needed.

### Stage 3.4 · Compare rolling ACWR and EWMA offline

Run `python -S -m scripts.compare_load` from the repository root for the
E6 detection results. Add `--daily` for the daily CSV. The [fixed basketball
schedule](docs/e6-protocol.md) and [results and checks](docs/rolling-ewma.md)
cover warm-up, missing days, response delays, misses and false alerts.
The dashboard and nutrition targets retain their existing calculations.

### Stage 3.5 · Reproduce the nutrition baseline

The [frozen target table](docs/nutrition-baseline.md) and API checks
preserve the existing rolling session-RPE calculation. Run
`python -S -m scripts.compare_nutrition` to compare both training metrics
and smoothing methods offline. Add `--daily` for individual results or
`--gap` to omit the D11 reading. See the [paired differences and checks](docs/nutrition-comparison.md).
This experiment leaves application targets unchanged.

### Stage 4.1 · Trace daily nutrition targets

The [versioned rule table](docs/nutrition-rules.md) separates published
formulas and reference ranges from project decisions. It traces inputs,
units and rounding through the fixed and dynamic targets.
Run `python -m pytest -q tests/unit/test_nutrition_rules.py` from the
repository root to compare both outputs against the
[four hand calculations](docs/nutrition-hand-checks.csv). These examples
start with the reported load ratio and require no user data.

### Stage 4.2 · Verify boundaries and effective dates

The [worked protocol](docs/nutrition-boundaries.md) and
[13 expected rows](docs/nutrition-boundaries.csv) check the order of
window rounding, ratio rounding and band selection. A separate history
test covers a same-day correction followed by a next-day edit.
Run `python -m pytest -q tests/api/test_nutrition_boundaries.py` from the
repository root. With the frontend built, run
`npm test -- nutrition-dates.spec.js` in `frontend` to check the actual
Chart.js tooltip dates and both target lines for all three nutrients.
The browser fixture stays on its demo day. The API test advances the
server date in isolation.

### Stage 4.4a · Check sport, goal and protein inputs

The [E3 protocol](docs/nutrition-parameters.md) traces the fields, their
evidence and the limits of goal-specific adjustments. Cross the
[14 training scenarios](docs/nutrition-parameters.csv) with four stored
goal strings and two stored protein values in temporary databases.
Run `python -m pytest -q tests/api/test_nutrition_parameters.py` from the
repository root. Each comparison checks the daily targets and the same
date inside a later trend. The profile forms accept the five dated inputs.

## Remaining nutrients

The dashboard shows the amount left to reach each load-adjusted target on the selected day.
In GET /api/summary, today.deviation.protein_g.remaining is in grams. The same field
is available for carb_g and energy_kcal in their respective units. Remaining is
max(0, target − intake), even within the ±10% status band. Positive differences
still show excess intake. Check today.incomplete_food_count before using these
figures for planning. Missing nutrient values make the totals provisional.
For each date, the API counts foods missing energy, protein or carbohydrate once.
The dashboard warning and the red protein markers share the same `false_green`
flag. It requires a complete log, a fixed protein status of `on target` or `over`,
and a load-adjusted status of `under`. A partial day still shows the recorded totals.

## Schema migrations with Alembic

A SQLAlchemy model describes the structure the application expects. A migration records
how to move a database from one version to the next. Git tracks these scripts in
`migrations/versions/`. Each SQLite file records its own revision in `alembic_version`.

Run these PowerShell commands from the project root after installing the dependencies
in `.venv`. The first line selects the development file explicitly.

```powershell
$env:FYP_DB_ENV = "development"
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic history
.\.venv\Scripts\python.exe -m alembic check
```

- `current` reads the selected file. `history` lists the revisions in the repository.
  `head` means the latest revision in the chain.
- `check` looks for database changes Alembic would propose from the current models.
  Review data transformations, constraints and any generated operations separately.
- To inspect the demo file, set `$env:FYP_DB_ENV = "demo"` and repeat the commands.
  The selection persists in this PowerShell session. Switch back when finished.

### Existing files and first setup

Back up existing files before migration. Run `python -m alembic upgrade head` in the
activated project environment for each existing file. Revision `0001` accepts the
original seven-table layout after checking its DDL against the frozen `data/schema.sql`
snapshot. It leaves the original tables in place. If the schema differs, inspect the
difference before proceeding. Using `stamp` would skip the checks and the migration.

For a missing file use one of the setup scripts below. They apply the migrations
and insert the sample records before publishing the new database. Starting the web
app never runs a migration. Downgrading below `0001` is blocked to protect existing data.

### Example workflow for a future model change

1. Start with a current development file and a verified backup. Edit the model in `models.py`.
2. Run `python -m alembic revision --autogenerate -m "describe the change"` once.
3. Review both `upgrade()` and `downgrade()` in the new revision. For example, a rename
   may appear as two operations that would discard data. Plan how existing rows will
   get values for new required columns.
4. Test the revision on a disposable copy. Check row counts, foreign keys and data
   values after upgrade and any reversible downgrade. The round-trip test in
   `tests/integration/test_migrations.py` adds and removes a temporary user column.
5. Apply the reviewed revision with `python -m alembic upgrade head` to each target
   separately. Run `python -m alembic current --check-heads`, `python -m alembic check`
   and the test suite. Commit the model and revision together.

## React dashboard

Run `npm --prefix frontend ci` and `npm --prefix frontend run build` before
starting FastAPI. The root opens React when the build is present. Use
`npm --prefix frontend test` from an activated Python environment after
installing Playwright Chromium. See the [verification guide](docs/stage-one.md)
for Node setup, the optional development proxy, local PostgreSQL and demo steps.

`GET /api/context` loads account and date information. `POST /api/food/preview`
returns an automatic resolution or options for review. For example, the demo
uses 180 g for `1 bowl of rice` and 100 g for `1 cup of broccoli`. Both use
the selected food's reference portion. In the demo, `2 bananas` uses two
120 g medium bananas. For `2 oats`, enter the total grams or keep the entry
unresolved because a serving of oats has no per-item weight. The log shows
[identification, weight source and relevant warnings](docs/stage-one.md#interpreting-food-records).
The old confidence percentages have been retired. The React dashboard
previews CSV text at `POST /api/logs/csv/preview`, saves at `POST /api/logs/csv`
and exports a separate report from `GET /api/logs/export.csv`.
[See the CSV template and limits](docs/stage-one.md#csv).

## Run the Web Prototype

Install dependencies with `python -m pip install -r requirements.txt`.
The server and USDA importer use `FYP_DB_ENV`. Restart the server after switching.
Setup commands always target their named file and refuse to replace existing data.

| Environment | File | One-time setup for a missing file |
| --- | --- | --- |
| development (default) | data/fyp.db | `python -m scripts.init_db` |
| demo | data/demo.db | `python -m scripts.seed_demo` |

For an existing development database, back up the file, then run these commands
from the project root in PowerShell. Use `demo` in the first line for the separate
six-week sample. Stop the server before switching files.

```powershell
$env:FYP_DB_ENV = "development"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

### Choose how to start

- **New account.** Open [Create account](http://127.0.0.1:8000/register). Choose an
  email and a 15–128 character passphrase. Registration signs you in. Enter weight,
  height, age, sex and usual activity level once to initialise nutrition targets.
  Your food and exercise logs start empty. Development opens on today's date.
- **Original prototype records.** To retain those logs under your preferred email,
  activate the original account before registering that email. Run this command
  in a local terminal with the desired `FYP_DB_ENV` selected, then open
  [Sign in](http://127.0.0.1:8000/login).

```powershell
.\.venv\Scripts\python.exe -m scripts.activate_owner
```

The command prompts for an unused email and a password twice. It can only update
the unclaimed seed account once. It preserves the account ID and all records.
Development and demo have independent accounts. To explore the six-week history,
activate the original account in demo and use the dashboard date links.
The demo opens on 28 November 2026.

### How sign-in works

1. `POST /api/auth/register` normalises the email and stores a salted Argon2id
   hash. `POST /api/auth/login` verifies the password and creates a fresh session.
2. The browser sends the random session token in an HttpOnly, SameSite=Lax cookie.
   The server stores its SHA-256 digest, account ID and expiry. Sessions last 12 hours.
   `GET /api/auth/me` returns the signed-in account and profile status.
3. `POST /api/auth/setup` creates the initial profile once. Each summary, insert
   and delete uses the authenticated ID. Accounts share the food catalogue.
   `POST /api/auth/logout` revokes the current session and clears its cookie.

The same-origin UI sends `X-Requested-With: XMLHttpRequest` on writes. Include this
header when testing the API with an HTTP client and preserve the session cookie.
The UI also sends `X-Account-ID` to detect stale tabs after an account switch.
Only the session determines ownership.

Swagger UI at `/docs` omits this custom header by default, so its write requests
receive HTTP 403. Use the dashboard or the API test client for writes. The Vite
dev server proxies relative `/api` requests to FastAPI and preserves the original
Host and Origin so that the server can check they match. Different ports create
different origins even when the scheme and hostname match.

This is a local prototype. Secure cookies require HTTPS except on loopback HTTP.
Registration and login share a per-process limit of 15 attempts per IP per minute.
Email verification, password recovery and distributed throttling are outside this
version. Protect the SQLite files and backups separately from web access.

### Personal profile and daily history

After initial setup, open **My profile** from the dashboard. Edit weight, height,
age, sex for the BMR calculation or usual activity level. Save changes to apply
them from the server's current local date. Demo mode uses its reference day,
28 November 2026. Viewing an older dashboard date does not backdate an edit.
Age is entered manually. Discard edits restores the last saved form values.

The initial profile is the baseline for dates before the first change. Existing
databases have no earlier measurements to reconstruct. Revision `0003` adds an
empty history table and leaves the current rows in place. On the first change
of each day, the app archives the previous inputs and updates the current row
in a single transaction. A second save that day corrects that day's values.
Downgrading to `0002` removes archived measurements. Back up the file first.

- `GET /api/profile` returns the signed-in user's `current` values, `version`,
  the date an edit takes effect (`effective_on`) and chronological `history`.
  The baseline has a null `effective_from`. The last entry is current.
- `PUT /api/profile` accepts the five fields from `current` together with the
  returned `version`. A stale version gets HTTP 409. Reload before retrying.
  The server supplies both ownership and the effective date.
- `GET /api/summary` selects the inputs in effect on the requested date. Each
  chart point uses its own day's measurements for fixed and dynamic targets,
  including `protein_fixed`, `carb_fixed` and `energy_fixed`. Historical targets
  are recalculated from those inputs and the training log using the current formulas.

### Optional food import

Run `python -m scripts.import_foods` in the activated environment with the intended
`FYP_DB_ENV` selected. It requires network access.

`scripts/import_foods.py` uses the USDA FoodData Central public `DEMO_KEY` by default. Set the `USDA_API_KEY` environment variable to use a personal key.

## Run the tests

Use the project root (the directory containing `main.py`). For a fresh checkout
in Windows PowerShell, create a virtual environment and install the development
dependencies once. This also installs the application requirements.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

The [Starlette TestClient](https://starlette.dev/testclient/) used by FastAPI
uses `httpx2`. A clean Python 3.13 environment with FastAPI 0.168.3, Starlette
1.11.2 and httpx2 2.18.1 passed the suite without the legacy `httpx` package.

Run the whole suite, one folder, or one parameterised example:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest tests/api -v
.\.venv\Scripts\python.exe -m pytest tests/unit/test_load.py::test_session_rpe -v
```

Use `-x` to stop at the first failure and `--lf` to rerun previously failed cases.
After activating the environment, `python -m pytest` works as a shorter command.

| Directory | What to put here |
| --- | --- |
| tests/unit | Calculations with inputs and independently specified expected results. Each parameter row runs as its own case. |
| tests/integration | SQLite queries, schema checks, transaction boundaries, food resolution and setup scripts. |
| tests/api | FastAPI TestClient requests covering HTTP status, validation, JSON responses and persisted changes. |

Pytest discovers functions named `test_*`. For example, `assert session_rpe(7.5, 60) == 450`
fails if the workload changes. Use `pytest.raises(ValueError)` for expected exceptions.

### Fixtures and isolation

Pytest supplies fixtures by argument name. The shared `tests/conftest.py` redirects
both database paths to a fresh temporary directory for each test. The `seeded_db`
fixture creates the minimal dataset. Request `session` for direct ORM work or
the signed-in `client` or anonymous `browser` in API tests. Commit fixture edits before testing
them through another connection. The `summary` fixture in `tests/api/conftest.py`
fetches the selected day's dashboard. USDA responses are simulated locally.
No server, database reset or network connection is needed to run the suite.

### Python statement coverage

```powershell
.\.venv\Scripts\python.exe -m pytest -q --cov --cov-report=term-missing --cov-report=html
```

Open `htmlcov/index.html` to inspect missed lines. The report includes the Python
application and scripts, excluding tests and the local environment. It measures
executed statements. Browser interactions and the scientific validity of the
nutrition model require separate evaluation.
