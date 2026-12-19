# Training-Load-Driven Nutrient Requirements and Intake Deviation

Nutrition targets that move with training load.

## Structure

- `domain/` — core calculation modules (`resolver.py`, `load.py`, `nutrition.py`, `deviation.py`)
- `data/` — SQLite schema (`schema.sql`) and minimal test seed (`seed.sql`)
- `scripts/` — database init (`init_db.py`), 6-week demo seed (`seed_demo.py`), and USDA API importer (`import_foods.py`)
- `templates/` — single-page web prototype (`index.html`)
- `tests/` — pytest unit, integration and API tests
- `database.py` — SQLite connections and safe database creation
- `main.py` — FastAPI server and REST JSON endpoints

## SQLAlchemy in this project

`models.py` maps the seven tables in `data/schema.sql`. The app opens existing
files only. Importing the models never creates tables or migrates data.
The SQL scripts still initialise fresh SQLite files. The date expressions,
database defaults and food import conflict handling require review for PostgreSQL.

For example, to read one user's food log in a Python shell from the project root:

```python
from sqlalchemy import select
from database import SessionLocal
from models import FoodLog

with SessionLocal() as session:
    query = select(FoodLog).where(FoodLog.user_id == 1).order_by(FoodLog.id)
    entries = session.scalars(query).all()
```

The example uses the prototype's fixed account. The application still needs authentication.
The engine uses the existing file checks and foreign-key settings. NullPool closes the
connection when a session releases it, keeping demo and temporary files separate.

For writes, the route uses `with SessionLocal.begin() as session`. A helper such as
`log_food` adds a record to that session. A flush sends pending SQL to the database
and can supply a generated ID. The enclosing transaction commits on success and
rolls back on error. See `tests/integration/test_orm.py` for a failed second write.

## Remaining nutrients

The dashboard shows the amount left to reach each load-adjusted target on the selected day.
In GET /api/summary, today.deviation.protein_g.remaining is in grams. The same field
is available for carb_g and energy_kcal in their respective units. Remaining is
max(0, target − intake), even within the ±10% status band. Positive differences
still show excess intake. Check today.incomplete_food_count before using these
figures for planning. Missing nutrient values make the totals provisional.

## Run the Web Prototype

Install dependencies with `python -m pip install -r requirements.txt`.
The server and USDA importer use `FYP_DB_ENV`. Restart the server after switching.
Setup commands always target their named file and refuse to replace existing data.

| Environment | File | One-time setup for a missing file |
| --- | --- | --- |
| development (default) | data/fyp.db | `python -m scripts.init_db` |
| demo | data/demo.db | `python -m scripts.seed_demo` |

For an existing development database, run `python -m uvicorn main:app --reload`
with FYP_DB_ENV unset. To run the six-week demo in PowerShell, use the following
commands after setup. The USDA import is optional and requires network access.

```powershell
$env:FYP_DB_ENV = "demo"
python -m scripts.import_foods
python -m uvicorn main:app --reload
```

After stopping the server, use `Remove-Item Env:FYP_DB_ENV` to return to development.
Both databases are local single-user prototypes. Keep independent backups.

Open `http://127.0.0.1:8000` in a browser.

`scripts/import_foods.py` uses the USDA FoodData Central public `DEMO_KEY` by default. Set the `USDA_API_KEY` environment variable to use a personal key.

## Run the tests

Use the project root (the directory containing `main.py`). For a fresh checkout
in Windows PowerShell, create a virtual environment and install the development
dependencies once. This also installs the application requirements.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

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
`client` in API tests for in-process HTTP. Commit fixture edits before testing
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
