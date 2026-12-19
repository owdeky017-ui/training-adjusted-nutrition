"""Database protection checks. All writes stay in a temporary directory."""

import os
import unittest
from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import database
from scripts import import_foods, init_db, seed_demo


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dev = Path(tmp.name) / "fyp.db"
        self.demo = Path(tmp.name) / "demo.db"
        self.enterContext(patch.dict(database.DATABASES, development=self.dev, demo=self.demo))
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("FYP_DB_ENV", None)
        self._stdout = self.enterContext(redirect_stdout(StringIO()))

    def test_select_environment(self):
        init_db.main()
        seed_demo.main()
        for mode, expected in [(None, 3), ("demo", 18)]:
            if mode:
                os.environ["FYP_DB_ENV"] = mode
            with closing(database.connect()) as conn:
                self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
                row = conn.execute("SELECT COUNT(*) AS n FROM foods").fetchone()
                self.assertEqual(row["n"], expected)

    def test_unknown_mode(self):
        os.environ["FYP_DB_ENV"] = "demoo"
        with self.assertRaises(ValueError):
            database.connect()

    def test_missing_database(self):
        with self.assertRaises(FileNotFoundError):
            database.connect()
        self.assertFalse(self.dev.exists())

    def test_existing_files_survive(self):
        for path, setup in [(self.dev, init_db.main), (self.demo, seed_demo.main)]:
            path.write_bytes(b"existing file")
            with self.assertRaises(FileExistsError):
                setup()
            self.assertEqual(path.read_bytes(), b"existing file")

    def test_interrupted_setup(self):
        with self.assertRaises(RuntimeError):
            with database.create_database("demo") as conn:
                conn.commit()
                raise RuntimeError("interrupted")
        self.assertEqual(list(self.demo.parent.iterdir()), [])

    def test_concurrent_creation(self):
        with self.assertRaises(FileExistsError):
            with database.create_database("development"):
                self.dev.write_bytes(b"other process")
        self.assertEqual(self.dev.read_bytes(), b"other process")

    def test_importer_uses_selected_database(self):
        init_db.main()
        seed_demo.main()
        original = self.dev.read_bytes()
        os.environ["FYP_DB_ENV"] = "demo"
        with patch.object(import_foods, "fetch_page", return_value=[]) as fetch:
            import_foods.import_foods()
        self.assertTrue(fetch.called)
        self.assertIn("total_foods=18", self._stdout.getvalue())
        self.assertEqual(self.dev.read_bytes(), original)
