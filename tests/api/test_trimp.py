"""Stage 3.3, calendar and coverage checks from docs/trimp-reference.md."""
from datetime import date, timedelta

import pytest

from domain.load import acute_load, chronic_load, load_ratio
from models import ExerciseLog, User

DAY = "2028-03-06"
RATES = {"average": {"bpm": 120}, "resting": {"bpm": 60}, "maximum": {"bpm": 180}}


def when(offset):
    return (date.fromisoformat(DAY) + timedelta(days=offset)).isoformat()


def add(client, offset, minutes, rpe, kind, avg=None):
    data = {"on_date": when(offset), "duration_min": minutes, "rpe": rpe, "session_type": kind}
    if avg is not None:
        data["heart_rate"] = {**RATES, "average": {"bpm": avg}}
    result = client.post("/api/exercise", json=data)
    result.raise_for_status()
    return result.json()


def check(session, data, acute, chronic, ratio, phase, week, month):
    ref = data["today"]["trimp"]
    assert data["series"][-1]["trimp"] == ref
    assert (ref["acute"], ref["chronic"], ref["ratio"], ref["phase"]) == (acute, chronic, ratio, phase)
    for period, (covered, total) in (("7d", week), ("28d", month)):
        assert ref["coverage"][period] == {"covered": covered, "total": total}
    day = data["today"]["date"]
    a = acute_load(session, 1, day, metric="trimp")
    c = chronic_load(session, 1, day, metric="trimp")
    assert (a, c, load_ratio(a, c)) == (acute, chronic, ratio)
    print(f"{day} acute={a} chronic={c} ratio={ratio} phase={phase} coverage={week}/{month}")


def test_hand_windows_mixed_day_and_delete(client, session, summary):
    original = add(client, -27, 90, 8, "basketball", 150)
    assert original["trimp"] == 182.3
    assert session.get(ExerciseLog, original["id"]).trimp == 182.3
    assert add(client, -6, 60, 5, "running", 120)["trimp"] == 50.1
    assert add(client, 0, 30, 6, "cycling", 150)["trimp"] == 60.8
    complete = summary(DAY)
    check(session, complete, 110.9, 73.3, 1.51, "high", (2, 2), (3, 3))
    assert complete["today"]["trimp"]["daily"] == 60.8

    missing = add(client, 0, 90, 8, "basketball")
    assert missing["trimp"] is None and "average" in missing["trimp_reason"]
    assert session.get(ExerciseLog, missing["id"]).trimp is None
    data = summary(DAY)
    check(session, data, None, None, None, "incomplete", (2, 3), (3, 4))
    assert data["today"]["trimp"]["daily"] is None
    assert data["today"]["trimp"]["coverage"]["day"] == {"covered": 1, "total": 2}
    assert data["today"]["load"]["acute"] == 1200
    assert data["today"]["load"]["ratio"] == 2.5
    assert data["today"]["dynamic_targets"]["carb_g"] > data["today"]["fixed_targets"]["carb_g"]
    client.delete(f"/api/exercise/{missing['id']}").raise_for_status()
    assert summary(DAY) == complete


def test_incomplete_older_window_only_and_expiry(client, session, summary):
    add(client, -7, 90, 8, "basketball")
    add(client, -6, 60, 5, "running", 120)
    add(client, 0, 30, 6, "cycling", 150)
    check(session, summary(DAY), 110.9, None, None, "incomplete", (2, 2), (2, 3))
    check(session, summary(when(20)), 0, None, None, "incomplete", (0, 0), (2, 3))
    check(session, summary(when(21)), 0, 27.7, 0, "deload", (0, 0), (2, 2))


def test_quiet_week_unmeasured_day_and_measured_zero_are_distinct(client, session, summary):
    empty = summary(DAY)
    check(session, empty, 0, 0, None, "baseline", (0, 0), (0, 0))
    assert empty["today"]["trimp"]["daily"] == 0
    add(client, -27, 90, 8, "basketball", 150)
    check(session, summary(DAY), 0, 45.6, 0, "deload", (0, 0), (1, 1))
    row = add(client, 0, 30, 4, "running", 60)
    assert row["trimp"] == 0 and row["trimp_reason"] is None
    check(session, summary(DAY), 0, 45.6, 0, "deload", (1, 1), (2, 2))
    add(client, 1, 90, 8, "basketball")
    missed = summary(when(1))
    check(session, missed, None, None, None, "incomplete", (1, 2), (1, 2))
    assert missed["today"]["trimp"]["daily"] is None


@pytest.mark.parametrize("sex,reason", [(None, "profile sex"), ("unknown", "Invalid"), ("male", None)])
def test_original_snapshot_only_never_backfill_on_read(session, summary, sex, reason):
    row = ExerciseLog(user_id=1, performed_at=DAY+"T11:00:00", duration_min=60, rpe=5,
                      hr_avg=120, hr_rest=60, hr_max=180, hr_sex=sex, trimp=99 if reason else None)
    session.add(row)
    session.commit()
    data = summary(DAY)
    log, = data["exercise_logs"]
    if reason:
        assert log["trimp"] is None and reason in log["trimp_reason"]
        check(session, data, None, None, None, "incomplete", (0, 1), (0, 1))
    else:
        assert log["trimp"] == 50.1
        check(session, data, 50.1, 12.5, 4.01, "high", (1, 1), (1, 1))
    session.refresh(row)
    assert row.trimp == (99 if reason else None)


def test_partial_readings_and_client_score_rejected(client, session, summary):
    payload = {"on_date": DAY, "duration_min": 30, "rpe": 6, "heart_rate": {"average": {"bpm": 120}}}
    assert client.post("/api/exercise", json={**payload, "trimp": 45}).status_code == 422
    response = client.post("/api/exercise", json=payload).json()
    assert response["trimp"] is None
    assert "resting" in response["trimp_reason"] and "maximum" in response["trimp_reason"]
    check(session, summary(DAY), None, None, None, "incomplete", (0, 1), (0, 1))


@pytest.mark.parametrize("span", [7, 28, 60])
def test_first_point_cross_account_and_boundaries(client, session, summary, span):
    other = User(email="second@example.org", password_hash="fixture")
    session.add(other)
    session.flush()
    session.add(ExerciseLog(user_id=other.id, performed_at=DAY+"T09:00:00", duration_min=15, rpe=2))
    session.commit()
    add(client, -28, 90, 8, "basketball")
    add(client, -27, 90, 8, "basketball", 150)
    add(client, -6, 60, 5, "running", 120)
    add(client, 0, 30, 6, "cycling", 150)
    add(client, 1, 90, 8, "basketball")
    data = summary(when(span - 1), days=span)
    first, second = data["series"][:2]
    assert first["date"] == DAY
    assert first["trimp"] == summary(DAY)["today"]["trimp"]
    assert first["trimp"]["ratio"] == 1.51
    assert second["trimp"]["ratio"] is None and second["trimp"]["phase"] == "incomplete"
