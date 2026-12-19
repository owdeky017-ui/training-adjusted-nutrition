from domain.load import acute_load, chronic_load, load_ratio
from sqlalchemy import delete

from models import ExerciseLog
from tests.fixtures import TestSession

db = TestSession()
db.execute(delete(ExerciseLog))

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
    db.add(ExerciseLog(user_id=1, performed_at=ts, trimp=t))

day = "2026-11-25"
a = acute_load(db, 1, day)
c = chronic_load(db, 1, day)
print("acute  =", a)
print("chronic=", c)
print("ratio  =", load_ratio(a, c))

db.execute(delete(ExerciseLog))
db.flush()

rpe_rows = [
    ("2026-11-25T18:00:00", 8.0, 60.0),
    ("2026-11-23T18:00:00", 6.0, 50.0),
    ("2026-11-10T18:00:00", 5.0, 40.0),
]
for ts, rpe, mins in rpe_rows:
    db.add(ExerciseLog(user_id=1, performed_at=ts, rpe=rpe, duration_min=mins))

a_rpe = acute_load(db, 1, day, metric="session_rpe")
c_rpe = chronic_load(db, 1, day, metric="session_rpe")
print("rpe acute  =", a_rpe)
print("rpe chronic=", c_rpe)
print("rpe ratio  =", load_ratio(a_rpe, c_rpe))

try:
    acute_load(db, 1, "2026-99-99")
    print("bad date   = FAILED")
except ValueError:
    print("bad date   = caught ValueError")

db.close()
