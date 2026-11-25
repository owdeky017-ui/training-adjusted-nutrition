import sqlite3
from load import acute_load, chronic_load, load_ratio

conn = sqlite3.connect("data/fyp.db")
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
conn.close()
