"""Loopback-only Playwright test service with its own throwaway six-week fixture."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import database
from auth import Registration, limit_attempts
from models import Food, FoodPortion
from scripts.activate_owner import activate
from scripts.seed_demo import main as populate


def create_app():
    from main import app

    tmp = TemporaryDirectory()
    app.state.browser_fixture = tmp
    # All browser contexts share 127.0.0.1. The dedicated API test exercises
    # the real per-IP limit without making this suite depend on execution speed.
    app.dependency_overrides[limit_attempts] = lambda: None
    os.environ["FYP_DB_ENV"] = "demo"
    database.DATABASES["demo"] = Path(tmp.name) / "demo.db"
    populate()
    # Two SR portion labels in a synthetic browser database. No external files or APIs.
    with database.SessionLocal.begin() as db:
        # The legacy demo assigns the banana ID to grilled chicken.
        chicken = db.get(Food, 1)
        assert chicken.name == "Chicken, breast, grilled"
        chicken.source = "fixture"
        db.flush()
        food = Food(source="usda_sr", source_id="173944", name="Bananas, raw", name_norm="bananas raw",
                    kcal_100g=89, protein_100g=1.09, carb_100g=22.84, fat_100g=0.33)
        db.add(food)
        db.flush()
        for code, label, grams in [("93511", "cup, mashed", 225), ("93512", "cup, sliced", 150)]:
            db.add(FoodPortion(food_id=food.id, source=food.source, fdc_id=food.source_id,
                               food_name=food.name, version="2018-04", portion_id=code, amount=1,
                               measure_unit_id="9999", measure_name="undetermined", portion_description="",
                               modifier=label, gram_weight=grams, unit="cup"))
    activate(Registration(email="demo@example.org", password="browser fixture only"))
    return app
