# Training-Load-Driven Nutrient Requirements and Intake Deviation

Nutrition targets that move with training load.

## Structure

- `domain/` — core calculation modules (`resolver.py`, `load.py`, `nutrition.py`, `deviation.py`)
- `data/` — SQLite schema (`schema.sql`) and minimal test seed (`seed.sql`)
- `scripts/` — database init (`init_db.py`), 6-week demo seed (`seed_demo.py`), and USDA API importer (`import_foods.py`)
- `templates/` — single-page web prototype (`index.html`)
- `tests/` — unit tests for each domain module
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
rolls back on error. See `tests/test_orm.py` for a failed second write.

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

## Run Unit Tests

```bash
python -m unittest -v tests.test_remaining tests.test_database tests.test_orm
python -m tests.test_resolver
python -m tests.test_load
python -m tests.test_load_window
python -m tests.test_nutrition
python -m tests.test_deviation
```

Tests use isolated databases. No database reset or re-import is needed.
