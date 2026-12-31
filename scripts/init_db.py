"""Create a development database with minimal sample records."""

import argparse

from database import DATA, create_database
from domain.exercises import validate_muscle_lists


def main(*, catalogue=False):
    with create_database("development") as conn:
        conn.executescript((DATA / "seed.sql").read_text(encoding="utf-8"))
        if catalogue:
            # These illustrative IDs actually identify bananas and chicken roll in SR.
            # Only namespace them when explicitly creating a NEW import-ready fixture.
            conn.execute("UPDATE foods SET source='fixture' WHERE id IN (1, 2)")
        # The original seed SQL is also used to test adoption of pre-migration databases.
        conn.execute("UPDATE exercise_log SET session_type='strength', source='demo' WHERE id=1")
        validate_muscle_lists(value for value, in conn.execute("SELECT primary_muscles FROM exercises"))
    print("Created the development database with the minimal seed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogue", action="store_true", help="Reserve SR identifiers for real imports")
    try:
        main(catalogue=parser.parse_args().catalogue)
    except FileExistsError as exc:
        raise SystemExit(str(exc)) from exc
