"""Exercise the guarded setup scripts only against the paths in conftest.py."""

import runpy
from contextlib import closing

import pytest

import database
from scripts import init_db, seed_demo


def test_select_environment(seeded_db, monkeypatch):
    seed_demo.main()
    for mode, expected in [(None, 3), ("demo", 18)]:
        if mode:
            monkeypatch.setenv("FYP_DB_ENV", mode)
        with closing(database.connect()) as conn:
            assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
            row = conn.execute("SELECT COUNT(*) AS n FROM foods").fetchone()
            assert row["n"] == expected


@pytest.mark.parametrize("bad_data", ["malformed", '"chest"', '["chest",42]'])
def test_invalid_muscle_lists_stop_demo_creation(db_paths, monkeypatch, bad_data):
    row = seed_demo.EXERCISES[0]
    monkeypatch.setattr(seed_demo, "EXERCISES", [(*row[:5], bad_data, row[6])])
    with pytest.raises(ValueError):
        seed_demo.main()
    assert not db_paths["demo"].exists()


def test_unknown_mode(monkeypatch):
    monkeypatch.setenv("FYP_DB_ENV", "demoo")
    with pytest.raises(ValueError, match="FYP_DB_ENV"):
        database.connect()


def test_missing_database_is_not_created(db_paths):
    with pytest.raises(FileNotFoundError):
        database.connect()
    assert not db_paths["development"].exists()


@pytest.mark.parametrize("mode, setup", [("development", init_db.main), ("demo", seed_demo.main)])
def test_existing_files_survive(db_paths, mode, setup):
    path = db_paths[mode]
    path.write_bytes(b"existing file")
    with pytest.raises(FileExistsError):
        setup()
    assert path.read_bytes() == b"existing file"


def test_interrupted_setup(tmp_path):
    with pytest.raises(RuntimeError, match="interrupted"):
        with database.create_database("demo") as conn:
            conn.commit()
            raise RuntimeError("interrupted")
    assert list(tmp_path.iterdir()) == []


def test_concurrent_creation(db_paths):
    path = db_paths["development"]
    with pytest.raises(FileExistsError):
        with database.create_database("development"):
            path.write_bytes(b"other process")
    assert path.read_bytes() == b"other process"


@pytest.mark.parametrize("mode, script", [("development", init_db), ("demo", seed_demo)])
def test_setup_command_refuses_to_replace_an_existing_database(db_paths, mode, script, monkeypatch):
    monkeypatch.setattr("sys.argv", [script.__file__])
    path = db_paths[mode]
    path.write_bytes(b"keep this database")
    with pytest.raises(SystemExit, match="Database already exists"):
        runpy.run_path(script.__file__, run_name="__main__")
    assert path.read_bytes() == b"keep this database"


def test_new_catalogue_only_namespaces_new_examples(db_paths, monkeypatch):
    monkeypatch.setattr("sys.argv", [init_db.__file__, "--catalogue"])
    runpy.run_path(init_db.__file__, run_name="__main__")
    with closing(database.connect()) as conn:
        assert [row["source"] for row in conn.execute("SELECT source FROM foods ORDER BY id")] == [
            "fixture", "fixture", "off"]
    before = db_paths["development"].read_bytes()
    with pytest.raises(SystemExit, match="Database already exists"):
        runpy.run_path(init_db.__file__, run_name="__main__")
    assert before == db_paths["development"].read_bytes()
