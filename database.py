"""SQLite connections and non-destructive setup for the local prototype."""

import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine, make_url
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


def sqlite_engine(opener):
    return create_engine("sqlite+pysqlite://", creator=opener, poolclass=NullPool)


def postgres_engine(url=None, *, schema=None):
    """Explicit local opt-in. Never redirect a normal SQLite launch or a test."""
    url = make_url(url if url is not None else os.environ["DATABASE_URL"])
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg")
    if (url.drivername != "postgresql+psycopg" or url.host not in ("localhost", "127.0.0.1", "::1")
            or set(url.query) - {"sslmode", "connect_timeout"}):
        raise ValueError("Use a local PostgreSQL URL with optional sslmode or connect_timeout.")
    if schema and not schema.isidentifier():
        raise ValueError("Invalid local schema name.")
    options = {"options": "-csearch_path=" + schema} if schema else {}
    return create_engine(url, connect_args=options)


SessionLocal = sessionmaker(bind=sqlite_engine(connect))


def current_engine():
    with SessionLocal() as db:
        return db.get_bind()


@contextmanager
def staged_database(mode):
    """Build privately, then publish only if the destination is still free."""
    from migrations import upgrade_staged_file

    target = DATABASES[mode]
    if target.exists():
        raise FileExistsError(f"Database already exists: {target}. No changes made.")
    with TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / "new.db"
        staged.touch(exist_ok=False)
        upgrade_staged_file(lambda: _open(staged))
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
        factory = sessionmaker(bind=sqlite_engine(lambda: _open(path)))
        with factory.begin() as session:
            yield session
