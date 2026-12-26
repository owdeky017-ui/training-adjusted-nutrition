"""Loopback-only Playwright test service with its own throwaway six-week fixture."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import database
from auth import Registration
from scripts.activate_owner import activate
from scripts.seed_demo import main as populate


def create_app():
    from main import app

    tmp = TemporaryDirectory()
    app.state.browser_fixture = tmp
    os.environ["FYP_DB_ENV"] = "demo"
    database.DATABASES["demo"] = Path(tmp.name) / "demo.db"
    populate()
    activate(Registration(email="demo@example.org", password="browser fixture only"))
    return app
