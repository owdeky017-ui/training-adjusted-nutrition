"""SQLite connections and non-destructive setup for the local prototype."""

import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

DATA = Path(__file__).resolve().parent / "data"
DATABASES = {"development": DATA / "fyp.db", "demo": DATA / "demo.db"}


def database_path():
    """Select a known database. Never fall back on a misspelled environment."""
    mode = os.environ.get("FYP_DB_ENV", "development")
    if mode not in DATABASES:
        raise ValueError("FYP_DB_ENV must be development or demo")
    return DATABASES[mode]


def _open(path):
    conn = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


def connect():
    """Open an existing application database without creating an empty file."""
    path = database_path()
    if not path.is_file():
        raise FileNotFoundError(f"Missing database {path}. See README for setup.")
    return _open(path)


def session_factory(opener):
    # Reuse the guarded SQLite opener. Each session releases its file on close.
    engine = create_engine("sqlite+pysqlite://", creator=opener, poolclass=NullPool)
    return sessionmaker(bind=engine)


SessionLocal = session_factory(connect)


@contextmanager
def staged_database(mode):
    """Build privately, then publish only if the destination is still free."""
    target = DATABASES[mode]
    if target.exists():
        raise FileExistsError(f"Database already exists: {target}. No changes made.")
    with TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / "new.db"
        staged.touch(exist_ok=False)
        with closing(_open(staged)) as conn:
            conn.executescript((DATA / "schema.sql").read_text(encoding="utf-8"))
        yield staged
        # Exclusive publication also protects a file created during seeding.
        if os.name == "nt":
            staged.rename(target)
        else:
            os.link(staged, target)


@contextmanager
def create_database(mode):
    """Raw connection for loading the original SQL seed script."""
    with staged_database(mode) as path:
        with closing(_open(path)) as conn:
            yield conn
            conn.commit()


@contextmanager
def create_demo_session():
    with staged_database("demo") as path:
        factory = session_factory(lambda: _open(path))
        with factory.begin() as session:
            yield session
