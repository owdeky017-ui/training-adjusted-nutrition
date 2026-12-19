"""Create a development database with minimal sample records."""

from database import DATA, create_database


def main():
    with create_database("development") as conn:
        conn.executescript((DATA / "seed.sql").read_text(encoding="utf-8"))
    print("Created data/fyp.db with the minimal seed.")


if __name__ == "__main__":
    try:
        main()
    except FileExistsError as exc:
        raise SystemExit(str(exc)) from exc
