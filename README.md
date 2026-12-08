# Training-Load-Driven Nutrient Requirements and Intake Deviation

Nutrition targets that move with training load.

## Structure

- `domain/` — core calculation modules (`resolver.py`, `load.py`, `nutrition.py`, `deviation.py`)
- `data/` — SQLite schema (`schema.sql`) and minimal test seed (`seed.sql`)
- `scripts/` — database init (`init_db.py`), 6-week demo seed (`seed_demo.py`), and USDA API importer (`import_foods.py`)
- `templates/` — single-page web prototype (`index.html`)
- `tests/` — unit tests for each domain module
- `main.py` — FastAPI server and REST JSON endpoints

## Run the Web Prototype

```bash
pip install -r requirements.txt
python -m scripts.seed_demo
python -m scripts.import_foods
uvicorn main:app --reload
```

Open `http://127.0.0.1:8000` in a browser.

`scripts/import_foods.py` uses the USDA FoodData Central public `DEMO_KEY` by default. Set the `USDA_API_KEY` environment variable to use a personal key.

## Run Unit Tests

```bash
python -m scripts.init_db
python -m tests.test_resolver
python -m tests.test_load
python -m tests.test_load_window
python -m tests.test_nutrition
python -m tests.test_deviation
```

Re-run `python -m scripts.seed_demo` and `python -m scripts.import_foods` afterwards to restore the 28-day demo dataset.
