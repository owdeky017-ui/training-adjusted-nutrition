# training-adjusted-nutrition

Nutrition targets that move with training load.

## Structure

- `domain/` — Core calculation modules (`resolver.py`, `load.py`, `nutrition.py`, `deviation.py`)
- `scripts/` — Database setup and demo data (`init_db.py`, `seed_demo.py`)
- `tests/` — Module verification scripts
- `data/` — SQLite schema (`schema.sql`), minimal test seed (`seed.sql`), and generated `fyp.db`
- `templates/` — Single-page Chart.js web prototype (`index.html`)
- `main.py` — FastAPI entry point and REST JSON API

## Run

    python -m scripts.init_db
    python -m tests.test_resolver
    python -m tests.test_load
    python -m tests.test_load_window
    python -m tests.test_nutrition
    python -m tests.test_deviation

## Web Prototype

    python -m scripts.seed_demo
    uvicorn main:app --reload
