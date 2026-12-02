import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
DB = DATA / "fyp.db"


def main():
    if DB.exists():
        DB.unlink()

    conn = sqlite3.connect(DB)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript((DATA / "schema.sql").read_text(encoding="utf-8"))
    conn.executescript((DATA / "seed.sql").read_text(encoding="utf-8"))
    conn.commit()

    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    print("tables:", tables)

    print("\n-- food_log --")
    for row in conn.execute(
            "SELECT logged_at, raw_text, quantity_g, protein_g, confidence, method "
            "FROM food_log ORDER BY logged_at"):
        print(row)

    total = conn.execute(
        "SELECT SUM(protein_g) FROM food_log WHERE user_id = 1").fetchone()[0]
    print(f"\ntoday protein = {total:.1f} g")

    conn.close()


main()
