"""Calendar windows include both endpoints and exclude future sessions."""

import pytest
from sqlalchemy import delete

from domain.load import acute_load, chronic_load, load_ratio
from models import ExerciseLog


@pytest.fixture
def empty_log(session):
    session.execute(delete(ExerciseLog))
    return session


def scored_session(timestamp, value):
    # At half reserve the male formula gives 1 AU per 1.19654 minutes.
    # Preserve the original calendar weights with reproducible inputs.
    return ExerciseLog(user_id=1, performed_at=timestamp, trimp=value, duration_min=value * 1.19654,
                       hr_avg=120, hr_rest=60, hr_max=180, hr_sex="male")


def test_original_trimp_example(empty_log):
    for day, load in [(25, 100), (24, 80), (23, 60), (22, 40), (21, 30), (20, 20), (19, 10), (18, 500)]:
        empty_log.add(scored_session(f"2026-11-{day}T18:00:00", load))
    acute = acute_load(empty_log, 1, "2026-11-25", metric="trimp")
    chronic = chronic_load(empty_log, 1, "2026-11-25", metric="trimp")
    assert acute == 340
    assert chronic == 210  # (340 + 500) / 4 weeks
    assert load_ratio(acute, chronic) == 1.62


def test_session_rpe_uses_weekly_baseline(empty_log):
    for day, rpe, minutes in [(25, 8, 60), (23, 6, 50), (10, 5, 40)]:
        empty_log.add(ExerciseLog(user_id=1, performed_at=f"2026-11-{day}T18:00:00",
                                  rpe=rpe, duration_min=minutes))
    acute = acute_load(empty_log, 1, "2026-11-25", metric="session_rpe")
    chronic = chronic_load(empty_log, 1, "2026-11-25", metric="session_rpe")
    assert acute == 780
    assert chronic == 245
    assert load_ratio(acute, chronic) == 3.18


def test_default_load_uses_recorded_rpe_even_when_trimp_differs(empty_log):
    day = "2026-11-25"
    empty_log.add_all([
        ExerciseLog(user_id=1, performed_at=f"{day}T08:00:00", rpe=7, duration_min=60),
        ExerciseLog(user_id=1, performed_at=f"{day}T16:00:00", rpe=3, duration_min=20, trimp=12),
    ])
    assert acute_load(empty_log, 1, day) == 480
    assert chronic_load(empty_log, 1, day) == 120
    # Neither a missing score nor an old number without a snapshot proves coverage.
    assert acute_load(empty_log, 1, day, metric="trimp") is None
    assert chronic_load(empty_log, 1, day, metric="trimp") is None


def test_calendar_boundaries_and_multiple_sessions(empty_log):
    # Powers of two make it possible to identify any incorrectly included row.
    events = [
        ("2026-10-28T23:59:59", 1),  # outside 28 days
        ("2026-10-29T00:00:00", 2),
        ("2026-11-18T23:59:59", 4),  # outside 7 days
        ("2026-11-19T00:00:00", 8),
        ("2026-11-25T00:00:00", 16),
        ("2026-11-25T23:59:59", 32),
        ("2026-11-26T00:00:00", 64),
    ]
    for timestamp, value in events:
        empty_log.add(scored_session(timestamp, value))
    assert acute_load(empty_log, 1, "2026-11-25", metric="trimp") == 56
    assert chronic_load(empty_log, 1, "2026-11-25", metric="trimp") == 15.5


def test_empty_load_window(empty_log):
    assert acute_load(empty_log, 1, "2026-11-25") == 0
    assert chronic_load(empty_log, 1, "2026-11-25") == 0


def test_invalid_date(session):
    with pytest.raises(ValueError):
        acute_load(session, 1, "2026-99-99")


def test_unknown_metric(session):
    with pytest.raises(ValueError, match="Unsupported load metric"):
        acute_load(session, 1, "2026-11-25", metric="unknown")
