"""A single bounded read can supply either algorithm, including long history."""
from datetime import date, timedelta

from sqlalchemy import event

from domain.load import daily_loads, ewma_windows, rolling_windows, session_windows
from models import ExerciseLog, User


def test_daily_loads_include_prior_history_and_preserve_missing_heart_rate(session):
    start = date(2028, 1, 1)
    end = start + timedelta(days=111)
    other = User(email="different@example.org", password_hash="fixture")
    session.add(other)
    session.flush()

    def log(offset, minutes, owner=1):
        day = start + timedelta(days=offset)
        return ExerciseLog(user_id=owner, performed_at=f"{day}T08:30:00", duration_min=minutes, rpe=5)

    session.add_all([log(-1, 99), log(0, 60), log(83, 90), log(111, 30), log(111, 20),
                     log(111, 99, other.id), log(112, 99)])
    session.flush()
    statements = []

    def record(conn, cursor, statement, params, context, many):
        statements.append(statement)

    conn = session.connection()
    event.listen(conn, "before_cursor_execute", record)
    try:
        calendar = daily_loads(session, 1, start, end)
        assert len(calendar) == 112
        assert list(calendar)[59] == "2028-02-29"
        loads = [day.rpe for day in calendar.values()]
        assert loads[0] == 300 and loads[83] == 450 and loads[-1] == 250
        assert sum(loads) == 1000
        assert calendar[end.isoformat()].total == 2
        assert calendar[end.isoformat()].covered == 0
        assert calendar["2028-02-29"].total == 0
        assert rolling_windows(loads)[-1] == (250, 62.5)
        assert ewma_windows(loads)[-1].chronic > ewma_windows(loads[:83] + [0] + loads[84:])[-1].chronic
        assert len(statements) == 1
        windows = session_windows(session, 1, end - timedelta(days=27), end)
        assert len(windows) == 28 and len(statements) == 2
        rpe, trimp = windows[end.isoformat()]
        assert rpe == (250, 62.5)
        assert trimp["coverage"]["28d"] == {"covered": 0, "total": 2}
        assert trimp["ratio"] is None
    finally:
        event.remove(conn, "before_cursor_execute", record)
