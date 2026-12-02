from pathlib import Path
import sqlite3
from domain.load import acute_load, chronic_load, load_ratio

DB = Path(__file__).resolve().parent.parent / "data" / "fyp.db"
conn = sqlite3.connect(DB)
conn.execute("PRAGMA foreign_keys = ON")
conn.execute("DELETE FROM exercise_log")

rows = [
    ("2026-11-25T18:00:00", 100.0),
    ("2026-11-24T18:00:00", 80.0),
    ("2026-11-23T18:00:00", 60.0),
    ("2026-11-22T18:00:00", 40.0),
    ("2026-11-21T18:00:00", 30.0),
    ("2026-11-20T18:00:00", 20.0),
    ("2026-11-19T18:00:00", 10.0),
    ("2026-11-18T18:00:00", 500.0),
]
for ts, t in rows:
    conn.execute(
        "INSERT INTO exercise_log (user_id, performed_at, trimp) VALUES (1, ?, ?)",
        (ts, t),
    )
conn.commit()

day = "2026-11-25"
a = acute_load(conn, 1, day)
c = chronic_load(conn, 1, day)
print("acute  =", a)
print("chronic=", c)
print("ratio  =", load_ratio(a, c))

conn.execute("DELETE FROM exercise_log")
conn.commit()

rpe_rows = [
    ("2026-11-25T18:00:00", 8.0, 60.0),
    ("2026-11-23T18:00:00", 6.0, 50.0),
    ("2026-11-10T18:00:00", 5.0, 40.0),
]
for ts, rpe, mins in rpe_rows:
    conn.execute(
        "INSERT INTO exercise_log (user_id, performed_at, rpe, duration_min) "
        "VALUES (1, ?, ?, ?)",
        (ts, rpe, mins),
    )
conn.commit()

a_rpe = acute_load(conn, 1, day, metric="session_rpe")
c_rpe = chronic_load(conn, 1, day, metric="session_rpe")
print("rpe acute  =", a_rpe)
print("rpe chronic=", c_rpe)
print("rpe ratio  =", load_ratio(a_rpe, c_rpe))

try:
    acute_load(conn, 1, "2026-99-99")
    print("bad date   = FAILED")
except ValueError:
    print("bad date   = caught ValueError")

conn.execute("DELETE FROM exercise_log")
conn.commit()
conn.close()
