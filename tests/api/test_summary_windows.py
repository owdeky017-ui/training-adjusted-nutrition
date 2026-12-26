"""Check the day-by-day contract independently of query batching."""
from datetime import date, timedelta

from sqlalchemy import event

from database import SessionLocal
from domain.deviation import daily_intake
from domain.load import acute_load, chronic_load, load_ratio
from models import ExerciseLog, FoodLog, ProfileHistory


def test_history_includes_preceding_training_and_empty_dates(session, summary):
    first = date(2026, 9, 1)
    for offset in (-28, -27, -7, -6, 0, 0, 3, 5, 6, 7):
        stamp = (first + timedelta(days=offset)).isoformat() + "T23:59:59"
        session.add(ExerciseLog(user_id=1, performed_at=stamp, rpe=7.5, duration_min=25))
        session.add(FoodLog(user_id=1, logged_at=stamp, raw_text="meal", kcal=100,
                            protein_g=12.3, carb_g=None if offset == 3 else 15))
    session.add(ProfileHistory(user_id=1, valid_until="2026-09-04", weight_kg=70,
                               height_cm=175, age=25, sex="male", activity_factor=1.5))
    session.commit()
    data = summary("2026-09-07")
    for day in data["series"]:
        d = day["date"]
        intake, missing = daily_intake(session, 1, d)
        assert day["protein_intake"] == intake["protein_g"]
        assert day["incomplete_food_count"] == missing
        assert day["ratio"] == load_ratio(acute_load(session, 1, d), chronic_load(session, 1, d))
        assert day["protein_fixed"] == (112 if d < "2026-09-04" else 125)
    assert data["today"]["load"]["acute"] == 937.5


def test_select_count_is_independent_of_span(summary):
    counts = []
    engine = SessionLocal.kw["bind"]

    def count(conn, cursor, statement, params, context, many):
        if statement.lstrip().upper().startswith("SELECT"):
            counts[-1] += 1

    event.listen(engine, "before_cursor_execute", count)
    try:
        for days in (7, 28, 60):
            counts.append(0)
            summary(days=days)
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert counts[0] == counts[1] == counts[2]
