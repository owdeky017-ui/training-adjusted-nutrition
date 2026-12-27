"""Create a development database with minimal sample records."""

from database import DATA, create_database
from domain.exercises import validate_muscle_lists


def main():
    with create_database("development") as conn:
        conn.executescript((DATA / "seed.sql").read_text(encoding="utf-8"))
        # The original seed SQL is also used to test adoption of pre-migration databases.
        conn.execute("UPDATE exercise_log SET session_type='strength', source='demo' WHERE id=1")
        validate_muscle_lists(value for value, in conn.execute("SELECT primary_muscles FROM exercises"))
    print("Created data/fyp.db with the minimal seed.")


if __name__ == "__main__":
    try:
        main()
    except FileExistsError as exc:
        raise SystemExit(str(exc)) from exc
