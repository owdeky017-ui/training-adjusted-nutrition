"""Shared fixtures. Each test has its own paths, even when run in demo mode."""

import pytest

import database
from scripts import init_db


@pytest.fixture(autouse=True)
def db_paths(tmp_path, monkeypatch):
    """Redirect both environments before any test can open a database."""
    paths = {"development": tmp_path / "fyp.db", "demo": tmp_path / "demo.db"}
    monkeypatch.setattr(database, "DATABASES", paths)
    monkeypatch.delenv("FYP_DB_ENV", raising=False)
    return paths


@pytest.fixture
def seeded_db(db_paths):
    """Create the three-food fixture once for this test, across all connections."""
    init_db.main()
    return db_paths["development"]


@pytest.fixture
def session(seeded_db):
    """Roll back uncommitted changes and release the file after the test."""
    with database.SessionLocal() as db:
        yield db
