"""Run a disposable loopback demo. All changes vanish on exit."""
import argparse
import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import uvicorn

import database
from scripts import import_exercises as library
from auth import Registration
from scripts.activate_owner import activate
from scripts.seed_demo import main as seed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8010)
    args = parser.parse_args()
    with (
        TemporaryDirectory(prefix="fyp-demo-") as tmp,
        patch.dict(os.environ, {"FYP_DB_ENV": "demo"}),
        patch.dict(database.DATABASES, {"demo": Path(tmp) / "demo.db"}),
    ):
        seed()
        if library.CACHE.is_file():
            items = library.parse(library.CACHE.read_bytes())
            with database.SessionLocal.begin() as db:
                library.import_exercises(db, items)
        password = secrets.token_urlsafe(18)
        activate(Registration(email="demo@example.org", password=password))
        print(f"Local demo only. Sign in as demo@example.org with {password}", flush=True)
        uvicorn.run("main:app", host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
