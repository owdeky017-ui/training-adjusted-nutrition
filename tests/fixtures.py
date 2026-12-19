"""Seed a disposable database without opening the application database."""

import sqlite3
from pathlib import Path

from database import session_factory


def seed_database(path=":memory:"):
    data = Path(__file__).resolve().parents[1] / "data"
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    for filename in ("schema.sql", "seed.sql"):
        conn.executescript((data / filename).read_text(encoding="utf-8"))
    return conn


# The test engine has no path to either application database.
TestSession = session_factory(seed_database)
