"""E2 session-RPE checks. See docs/session-rpe-baseline.md for the hand calculations."""

import pytest

from domain.load import acute_load, chronic_load, load_ratio
from models import ExerciseLog, User

DAY = "2028-03-06"
# Date, session type, minutes, RPE, expected single-session load.
CYCLING = ("2028-02-08", "cycling", 100, 8, 800)
RUN = ("2028-02-20", "running", 75, 8, 600)
STRENGTH = ("2028-02-29", "strength", 30, 6, 180)
TODAY = [(DAY, "basketball", 45, 8, 360), (DAY, "running", 15, 4, 60)]


def check_windows(session, summary, acute, chronic, ratio, phase):
    """Compare both calculation paths with fixed answers, not with one another."""
    direct_acute = acute_load(session, 1, DAY)
    direct_chronic = chronic_load(session, 1, DAY)
    direct = (direct_acute, direct_chronic, load_ratio(direct_acute, direct_chronic))
    data = summary(DAY, days=28)
    load = data["today"]["load"]
    last = data["series"][-1]
    print(f"direct={direct} dashboard={load} trend={last['ratio']}")

    assert direct == (acute, chronic, ratio)
    assert load == {"acute": acute, "chronic": chronic, "ratio": ratio, "phase": phase}
    assert (last["date"], last["ratio"], last["phase"]) == (DAY, ratio, phase)
    if ratio is None:
        assert data["today"]["dynamic_targets"] == data["today"]["fixed_targets"]
    return data["exercise_logs"]


@pytest.mark.parametrize("entries, acute, chronic, ratio, phase", [
    pytest.param([(DAY, "basketball", 60, 7, 420)], 420, 105, 4, "high", id="single"),
    pytest.param(TODAY, 420, 105, 4, "high", id="same-day"),
    pytest.param([CYCLING, RUN, STRENGTH, *TODAY], 600, 500, 1.20, "normal", id="leap-day"),
    pytest.param([CYCLING, RUN, ("2028-02-28", "strength", 30, 6, 180), *TODAY],
                 420, 500, 0.84, "normal", id="outside-seven"),
    pytest.param([("2028-02-07", "cycling", 100, 8, 800), RUN, STRENGTH, *TODAY],
                 600, 300, 2, "high", id="outside-28"),
    pytest.param([CYCLING, RUN], 0, 350, 0, "deload", id="quiet-week"),
    pytest.param([], 0, 0, None, "baseline", id="empty"),
    pytest.param([("2028-02-20", "running", 44, 7.5, 330), STRENGTH, (DAY, "basketball", 42, 6, 252)],
                 432, 190.5, 2.27, "high", id="decimal-rpe"),
    # 120.04 + 120.04 must be summed before rounding the window to 240.1.
    pytest.param([("2028-03-05", "running", 30.01, 4, 120), (DAY, "running", 30.01, 4, 120)],
                 240.1, 60, 4, "high", id="fractional-minutes"),
])
def test_session_rpe_reference(client, session, summary, entries, acute, chronic, ratio, phase):
    expected_today = {}
    for day, kind, minutes, rpe, expected in entries:
        response = client.post("/api/exercise", json={
            "on_date": day, "session_type": kind, "duration_min": minutes, "rpe": rpe,
        })
        response.raise_for_status()
        row = response.json()
        assert (row["session_type"], row["session_rpe"]) == (kind, expected)
        if day == DAY:
            expected_today[row["id"]] = (kind, expected)

    logs = check_windows(session, summary, acute, chronic, ratio, phase)
    assert {row["id"]: (row["session_type"], row["session_rpe"]) for row in logs} == expected_today


def test_session_rpe_calendar_edges_and_first_visible_point(session, summary):
    # The form uses a fixed time. Insert exact timestamps to exercise both sides of midnight.
    other = User(email="second@example.org", password_hash="fixture")
    session.add(other)
    session.flush()
    for owner, stamp, minutes in [
        (1, "2028-02-07T23:59:59", 10),  # outside both
        (1, "2028-02-08T00:00:00", 20),  # first second of the 28 days
        (1, "2028-02-28T23:59:59", 30),  # chronic only
        (1, "2028-02-29T00:00:00", 40),  # first second of the 7 days
        (1, "2028-03-06T23:59:59", 60),  # end of D
        (1, "2028-03-07T00:00:00", 80),  # future
        (other.id, "2028-03-06T12:00:00", 150),
    ]:
        session.add(ExerciseLog(user_id=owner, performed_at=stamp, duration_min=minutes, rpe=4))
    session.commit()

    logs = check_windows(session, summary, 400, 150, 2.67, "high")
    assert [row["session_rpe"] for row in logs] == [240]
    assert acute_load(session, other.id, DAY) == 600
    for span, end in [(7, "2028-03-12"), (28, "2028-04-02"), (60, "2028-05-04")]:
        first = summary(end, days=span)["series"][0]
        assert (first["date"], first["ratio"], first["phase"]) == (DAY, 2.67, "high")
