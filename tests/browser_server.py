"""Loopback-only Playwright test service with its own throwaway six-week fixture."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import database
from auth import Registration, limit_attempts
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
    activate(Registration(email="demo@example.org", password="browser fixture only"))
    return app
